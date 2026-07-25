from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore
from raven.tui_rpc.errors import ConfigValidationError
from raven.tui_rpc.methods.gtm import (
    gtm_demo_advance,
    gtm_demo_create,
    gtm_get,
    gtm_list,
)


@pytest.fixture
def service(tmp_path: Path) -> GtmMissionService:
    return GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))


async def test_gtm_demo_rpc_creates_lists_and_reads_mission(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)
    mission = created["mission"]

    listed = await gtm_list({}, service=service)
    fetched = await gtm_get({"mission_id": mission["id"]}, service=service)

    assert [item["id"] for item in listed["missions"]] == [mission["id"]]
    assert fetched["mission"]["leader"]["platform"] == "codex"
    assert len(fetched["mission"]["workers"]) == 5


async def test_gtm_demo_rpc_advances_to_handoff(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)

    advanced = await gtm_demo_advance(
        {"mission_id": created["mission"]["id"], "steps": 7},
        service=service,
    )

    mission = advanced["mission"]
    assert mission["status"] == "completed"
    assert mission["leader"]["platform"] == "claude_code"
    assert mission["evolutions"][-1]["status"] == "promoted"


async def test_gtm_rpc_rejects_invalid_params(service: GtmMissionService) -> None:
    with pytest.raises(ConfigValidationError):
        await gtm_get({}, service=service)

    with pytest.raises(ConfigValidationError):
        await gtm_demo_advance({"mission_id": "missing", "steps": 0}, service=service)
