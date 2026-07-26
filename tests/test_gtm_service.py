from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.models import HostIdentity, MissionPlan
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore


def _service(tmp_path: Path) -> GtmMissionService:
    return GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))


def _create_mission(service: GtmMissionService):
    return service.create_mission(
        title="Launch Raven",
        objective="Refresh the Raven positioning.",
        brand="raven",
        leader=HostIdentity(platform="claude_code", label="Claude Code"),
    )


def _plan_for(mission_id: str) -> MissionPlan:
    return MissionPlan(
        mission_id=mission_id,
        recipe_id="gtm.launch.v1",
        objective_summary="Refresh the Raven positioning.",
    )


def test_set_mission_plan_stores_a_plan_for_its_own_mission(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)

    updated = service.set_mission_plan(mission.id, _plan_for(mission.id))

    assert updated.plan is not None
    assert updated.plan.mission_id == mission.id
    assert any(event.type == "mission.planned" for event in updated.events)


def test_set_mission_plan_rejects_a_plan_compiled_for_a_different_mission(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission_a = _create_mission(service)
    mission_b = _create_mission(service)

    with pytest.raises(ValueError, match=f"{mission_a.id}.*{mission_b.id}|{mission_b.id}.*{mission_a.id}"):
        service.set_mission_plan(mission_b.id, _plan_for(mission_a.id))
