from __future__ import annotations

import asyncio
import json
from pathlib import Path

from raven.agent.loop import AgentLoop
from raven.gtm.adapters.signal import MarketSignalSearchTool
from raven.gtm.models import HostIdentity
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest
from raven.gtm.store import GtmMissionStore
from raven.providers.base import StreamDelta
from raven.spine.events import ToolEvent, ToolPhase
from raven.spine.message import ChatType, Source
from raven.spine.turn import Origin, TurnRequest


class _Search:
    calls: list[str] = []

    async def execute(self, **kwargs) -> str:
        self.calls.append(kwargs["query"])
        return (
            "1. Raven ships durable missions\n"
            "   https://example.test/raven-launch\n"
            "   Raven now persists mission state across host restarts.\n"
        )


class _QueryEchoSearch:
    """Gives every query its own URL, so a stray call cannot hide behind the
    single-row-per-source_url dedupe in ``record_evidence``."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    async def execute(self, **kwargs) -> str:
        query = kwargs["query"]
        self.queries.append(query)
        slug = query.replace(" ", "-")
        return f"1. Result for {query}\n   https://example.test/{slug}\n   Snippet about {query}.\n"


class _Fetch:
    async def execute(self, **kwargs) -> str:
        return f"Full page body for {kwargs['url']} describing durable missions."


class _JsonFetch:
    async def execute(self, **kwargs) -> str:
        return json.dumps(
            {
                "url": kwargs["url"],
                "finalUrl": kwargs["url"],
                "status": 200,
                "extractor": "jina-reader",
                "extractMode": "markdown",
                "truncated": False,
                "length": 71,
                "text": "Raven ships durable missions and survives host restarts in production.",
            }
        )


class _TwoResultSearch:
    async def execute(self, **kwargs) -> str:
        return (
            "1. Alpha result headline\n"
            "   https://example.test/alpha\n"
            "   Alpha snippet mentions only alpha content here.\n"
            + ("-" * 600)
            + "\n2. Beta result headline\n"
            "   https://example.test/beta\n"
            "   Beta snippet mentions only beta content here.\n"
        )


def _service(tmp_path: Path) -> tuple[GtmMissionService, str]:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    mission = service.create_mission(
        title="Promote Raven",
        objective="Promote Raven.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    return service, mission.id


def _tool(tmp_path: Path) -> tuple[MarketSignalSearchTool, GtmMissionService, str]:
    service, mission_id = _service(tmp_path)
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=_Search(),
        fetch_tool=_Fetch(),
    )
    return tool, service, mission_id


def _lend_and_execute(tool: MarketSignalSearchTool, **kwargs) -> str:
    """Call the tool the way the Agent Loop does: inside the turn that borrowed it.

    The tool refuses a call arriving without that authorization, so a test that
    skipped it would only ever exercise the refusal.
    """

    async def _call() -> str:
        token = tool.authorize_turn()
        try:
            return await tool.execute(**kwargs)
        finally:
            tool.reset_turn_authorization(token)

    return asyncio.run(_call())


def test_search_records_evidence_with_source_and_digest(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    output = _lend_and_execute(tool, query="raven durable missions")
    records = service.get_mission(mission_id).evidence_records
    assert len(records) == 1
    record = records[0]
    assert record.source_url == "https://example.test/raven-launch"
    assert record.retrieved_with == "market_signal_search"
    assert record.content_digest.startswith("sha256:")
    assert record.retrieved_at
    assert record.id in output
    assert record.source_url in output


def test_search_output_tags_every_result_with_its_evidence_id(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    output = _lend_and_execute(tool, query="raven")
    record = service.get_mission(mission_id).evidence_records[0]
    assert f"[{record.id}]" in output
    assert "Cite the evidence id" in output


def test_search_deduplicates_repeated_urls(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    _lend_and_execute(tool, query="raven")
    _lend_and_execute(tool, query="raven again")
    records = service.get_mission(mission_id).evidence_records
    assert len(records) == 1


def test_fetch_deepens_an_existing_evidence_excerpt(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    _lend_and_execute(tool, query="raven")
    _lend_and_execute(tool, query="raven", fetch_url="https://example.test/raven-launch")
    record = service.get_mission(mission_id).evidence_records[0]
    assert "Full page body" in record.excerpt


def test_an_unlent_call_records_nothing_and_never_searches(tmp_path: Path) -> None:
    service, mission_id = _service(tmp_path)
    search = _QueryEchoSearch()
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=search,
        fetch_tool=_Fetch(),
    )

    refusal = asyncio.run(tool.execute(query="raven"))

    assert refusal.startswith("Error:")
    assert mission_id in refusal
    assert search.queries == []
    assert service.get_mission(mission_id).evidence_records == []


def test_an_unlent_fetch_records_nothing(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    _lend_and_execute(tool, query="raven")
    before = service.get_mission(mission_id).evidence_records[0].excerpt

    refusal = asyncio.run(tool.execute(query="raven", fetch_url="https://example.test/raven-launch"))

    assert refusal.startswith("Error:")
    assert service.get_mission(mission_id).evidence_records[0].excerpt == before


def test_tool_schema_declares_query_and_optional_fetch_url(tmp_path: Path) -> None:
    tool, _, _ = _tool(tmp_path)
    assert tool.name == "market_signal_search"
    assert tool.parameters["required"] == ["query"]
    assert "fetch_url" in tool.parameters["properties"]


def test_fetch_extracts_page_text_from_a_json_envelope(tmp_path: Path) -> None:
    service, mission_id = _service(tmp_path)
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=_Search(),
        fetch_tool=_JsonFetch(),
    )
    _lend_and_execute(tool, query="raven", fetch_url="https://example.test/raven-launch")
    record = service.get_mission(mission_id).evidence_records[0]
    assert "Raven ships durable missions and survives host restarts" in record.excerpt
    for envelope_key in ("finalUrl", "extractor", "extractMode", "truncated", "jina-reader"):
        assert envelope_key not in record.excerpt
    assert record.content_digest == content_digest(record.excerpt)


def test_fetch_falls_back_to_raw_response_when_not_json(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    _lend_and_execute(tool, query="raven")
    _lend_and_execute(tool, query="raven", fetch_url="https://example.test/raven-launch")
    record = service.get_mission(mission_id).evidence_records[0]
    assert "Full page body" in record.excerpt
    assert record.content_digest == content_digest(record.excerpt)


def test_search_gives_each_url_its_own_excerpt(tmp_path: Path) -> None:
    service, mission_id = _service(tmp_path)
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=_TwoResultSearch(),
        fetch_tool=_Fetch(),
    )
    _lend_and_execute(tool, query="raven")
    records = service.get_mission(mission_id).evidence_records
    assert len(records) == 2
    alpha = next(item for item in records if item.source_url == "https://example.test/alpha")
    beta = next(item for item in records if item.source_url == "https://example.test/beta")
    assert alpha.excerpt != beta.excerpt
    assert "alpha" in alpha.excerpt.lower()
    assert "beta" not in alpha.excerpt.lower()
    assert "beta" in beta.excerpt.lower()
    assert "alpha" not in beta.excerpt.lower()
    assert alpha.content_digest == content_digest(alpha.excerpt)
    assert beta.content_digest == content_digest(beta.excerpt)


def test_repeated_url_cites_the_original_evidence_id(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    first_output = _lend_and_execute(tool, query="raven")
    second_output = _lend_and_execute(tool, query="raven again")
    records = service.get_mission(mission_id).evidence_records
    assert len(records) == 1
    evidence_id = records[0].id
    assert f"[{evidence_id}]" in first_output
    assert f"[{evidence_id}]" in second_output


class _CompactSearch:
    async def execute(self, **kwargs) -> str:
        del kwargs
        return (
            "1. Alpha result about durable missions\n"
            "   https://example.test/alpha\n"
            "   Alpha snippet body.\n"
            "2. Beta result about pricing pages\n"
            "   https://example.test/beta\n"
            "   Beta snippet body.\n"
        )


def test_compact_search_results_do_not_share_excerpts(tmp_path: Path) -> None:
    service, mission_id = _service(tmp_path)
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=_CompactSearch(),
        fetch_tool=_Fetch(),
    )
    _lend_and_execute(tool, query="raven")
    alpha, beta = service.get_mission(mission_id).evidence_records
    assert alpha.source_url.endswith("/alpha")
    assert alpha.excerpt != beta.excerpt
    assert "Alpha snippet body" in alpha.excerpt
    assert "Beta snippet body" in beta.excerpt
    # The integrity property that matters for citation: an excerpt never contains
    # a URL other than its own, so a model cannot misattribute the text to a
    # different source. Adjacent lines from a neighbouring result can still fall
    # inside the window, because separating them would mean parsing a specific
    # search tool's layout, which is not a contract this adapter owns.
    assert beta.source_url not in alpha.excerpt
    assert alpha.source_url not in beta.excerpt


_MISSION_PROMPT = "collect the launch signals"
_CHAT_PROMPT = "what is the weather"


def _tool_call(name: str, query: str) -> StreamDelta:
    return StreamDelta(
        content=None,
        tool_call_delta={
            "tool_calls": [
                {
                    "index": 0,
                    "id": f"call-{query}",
                    "function": {"name": name, "arguments": json.dumps({"query": query})},
                }
            ]
        },
    )


class _OverlappingTurnProvider:
    """One provider driving two turns that really overlap on one AgentLoop.

    The mission turn parks inside its first LLM call until the chat turn has
    finished, so the chat turn always runs while the mission tool sits in the
    shared registry. The overlap is scheduled by these two events, never raced.
    """

    def __init__(self) -> None:
        self.mission_parked = asyncio.Event()
        self.chat_finished = asyncio.Event()
        self.chat_tool_definitions: list[list[str]] = []
        self._mission_calls = 0
        self._chat_calls = 0

    async def chat_stream(self, **kwargs):
        prompt = "\n".join(str(message.get("content", "")) for message in kwargs["messages"])
        if _CHAT_PROMPT in prompt:
            self._chat_calls += 1
            self.chat_tool_definitions.append([entry["function"]["name"] for entry in kwargs["tools"] or []])
            if self._chat_calls == 1:
                yield _tool_call("market_signal_search", "unrelated chat question")
                return
            yield StreamDelta(content="chat answered")
            return
        self._mission_calls += 1
        if self._mission_calls == 1:
            self.mission_parked.set()
            await self.chat_finished.wait()
            yield _tool_call("market_signal_search", "raven durable missions")
            return
        yield StreamDelta(content="mission draft")

    def get_default_model(self) -> str:
        return "fake/model"


def _req(text: str, *, conversation: str) -> TurnRequest:
    return TurnRequest(
        origin=Origin.USER,
        source=Source(channel="cli", chat_id=conversation, sender_id="u", chat_type=ChatType.DM),
        text=text,
        conversation=conversation,
    )


class _Sink:
    def __init__(self) -> None:
        self.events: list = []

    async def __call__(self, event) -> None:
        self.events.append(event)


def _drain() -> list:
    return []


def _completed_tool_result(sink: _Sink) -> str:
    event = next(e for e in sink.events if isinstance(e, ToolEvent) and e.phase is ToolPhase.COMPLETE)
    return event.result_preview


async def test_an_overlapping_turn_cannot_use_the_mission_tool_lent_to_another_turn(tmp_path: Path) -> None:
    # The registry is one table for every turn, so while a mission node turn holds
    # its injected market_signal_search a concurrent chat turn on the same loop can
    # reach the name. Only the borrowing turn may spend it: a call from anywhere
    # else would file an EvidenceRecord against a mission that conversation has
    # nothing to do with, inflating its evidence count and evidence_quality.
    service, mission_id = _service(tmp_path)
    search = _QueryEchoSearch()
    tool = MarketSignalSearchTool(
        service=service,
        mission_id=mission_id,
        search_tool=search,
        fetch_tool=_Fetch(),
    )
    provider = _OverlappingTurnProvider()
    loop = AgentLoop(provider=provider, workspace=tmp_path)

    async def _noop() -> None:
        return None

    loop._start_executor = _noop
    loop._connect_mcp = _noop
    mission_sink, chat_sink = _Sink(), _Sink()

    mission_turn = asyncio.create_task(
        loop.run_turn(
            _req(_MISSION_PROMPT, conversation=f"mission:{mission_id}:node:market_signals"),
            mission_sink,
            _drain,
            extra_tools=[tool],
        )
    )
    await provider.mission_parked.wait()
    assert loop.tools.has("market_signal_search")  # the overlap is real, not theoretical
    await loop.run_turn(_req(_CHAT_PROMPT, conversation="cli:direct"), chat_sink, _drain)
    provider.chat_finished.set()
    await mission_turn

    # The residual window the guard covers: definitions come from the one shared
    # table, so the chat turn is still offered the name and it is the tool, not the
    # registry, that refuses the call.
    assert [names for names in provider.chat_tool_definitions if "market_signal_search" in names]
    assert "outside its mission" in _completed_tool_result(chat_sink)
    assert search.queries == ["raven durable missions"]  # the chat query never reached the web
    records = service.get_mission(mission_id).evidence_records
    assert [row.source_url for row in records] == ["https://example.test/raven-durable-missions"]
    assert "raven-durable-missions" in _completed_tool_result(mission_sink)
