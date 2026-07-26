from __future__ import annotations

import asyncio
from pathlib import Path

from raven.gtm.adapters.signal import MarketSignalSearchTool
from raven.gtm.models import HostIdentity
from raven.gtm.service import GtmMissionService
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
