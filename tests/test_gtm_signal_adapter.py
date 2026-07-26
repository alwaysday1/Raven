from __future__ import annotations

import asyncio
import json
from pathlib import Path

from raven.gtm.adapters.signal import MarketSignalSearchTool
from raven.gtm.models import HostIdentity
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest
from raven.gtm.store import GtmMissionStore


class _Search:
    calls: list[str] = []

    async def execute(self, **kwargs) -> str:
        self.calls.append(kwargs["query"])
        return (
            "1. Raven ships durable missions\n"
            "   https://example.test/raven-launch\n"
            "   Raven now persists mission state across host restarts.\n"
        )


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


def test_search_records_evidence_with_source_and_digest(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    output = asyncio.run(tool.execute(query="raven durable missions"))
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
    output = asyncio.run(tool.execute(query="raven"))
    record = service.get_mission(mission_id).evidence_records[0]
    assert f"[{record.id}]" in output
    assert "Cite the evidence id" in output


def test_search_deduplicates_repeated_urls(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    asyncio.run(tool.execute(query="raven"))
    asyncio.run(tool.execute(query="raven again"))
    records = service.get_mission(mission_id).evidence_records
    assert len(records) == 1


def test_fetch_deepens_an_existing_evidence_excerpt(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    asyncio.run(tool.execute(query="raven"))
    asyncio.run(tool.execute(query="raven", fetch_url="https://example.test/raven-launch"))
    record = service.get_mission(mission_id).evidence_records[0]
    assert "Full page body" in record.excerpt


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
    asyncio.run(tool.execute(query="raven", fetch_url="https://example.test/raven-launch"))
    record = service.get_mission(mission_id).evidence_records[0]
    assert "Raven ships durable missions and survives host restarts" in record.excerpt
    for envelope_key in ("finalUrl", "extractor", "extractMode", "truncated", "jina-reader"):
        assert envelope_key not in record.excerpt
    assert record.content_digest == content_digest(record.excerpt)


def test_fetch_falls_back_to_raw_response_when_not_json(tmp_path: Path) -> None:
    tool, service, mission_id = _tool(tmp_path)
    asyncio.run(tool.execute(query="raven"))
    asyncio.run(tool.execute(query="raven", fetch_url="https://example.test/raven-launch"))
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
    asyncio.run(tool.execute(query="raven"))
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
    first_output = asyncio.run(tool.execute(query="raven"))
    second_output = asyncio.run(tool.execute(query="raven again"))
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
    asyncio.run(tool.execute(query="raven"))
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
