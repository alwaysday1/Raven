from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.mcp_server import create_mcp_server
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore


@pytest.mark.asyncio
async def test_mcp_server_exposes_host_led_mission_tools(tmp_path: Path):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    tools = await server.list_tools()
    names = {tool.name for tool in tools}
    descriptions = {tool.name: tool.description for tool in tools}

    assert "raven_gtm_list_missions" in names
    assert "raven_gtm_create_mission" in names
    assert "raven_gtm_add_work_item" in names
    assert "raven_gtm_start_work_item" in names
    assert "raven_gtm_record_artifact" in names
    assert "raven_gtm_set_evolution_status" in names
    assert "raven_gtm_handoff" in names
    assert "raven_gtm_create_sample_mission" in names
    assert "raven_gtm_advance_sample_mission" in names
    assert all(descriptions[name] for name in names)
