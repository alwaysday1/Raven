from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.models import Artifact, HostIdentity, SkillInvocation, UsageTotals
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore, MissionNotFoundError


def _service(tmp_path: Path) -> GtmMissionService:
    return GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))


def _mission(service: GtmMissionService):
    return service.create_mission(
        title="Promote Raven",
        objective="Promote Raven in 14 days.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )


def _invocation(**overrides) -> SkillInvocation:
    payload = {
        "work_item_id": "work_1",
        "skill_id": "local/gtm-market-signals",
        "skill_version": "1.2.0",
        "content_digest": "sha256:deadbeef",
        "host": HostIdentity(platform="raven", label="Raven Agent Loop"),
        "model": "test-model",
        "provider": "openrouter",
        "tool_names": ["web_search"],
    }
    payload.update(overrides)
    return SkillInvocation(**payload)


def test_open_invocation_records_running_row(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    invocation = _invocation()
    updated = service.open_skill_invocation(mission.id, invocation)
    assert [item.id for item in updated.skill_invocations] == [invocation.id]
    assert updated.skill_invocations[0].outcome == "running"
    assert updated.skill_invocations[0].finished_at is None
    assert any(event.type == "skill.invoked" for event in updated.events)


def test_close_invocation_records_usage_and_outputs(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    invocation = _invocation()
    service.open_skill_invocation(mission.id, invocation)
    updated = service.close_skill_invocation(
        mission.id,
        invocation.id,
        outcome="success",
        token_usage=UsageTotals(input_tokens=120, output_tokens=45, cost_usd=0.02),
        output_artifact_ids=["artifact_1"],
        tool_names=["web_search", "web_fetch"],
    )
    row = updated.skill_invocations[0]
    assert row.outcome == "success"
    assert row.finished_at is not None
    assert row.token_usage.input_tokens == 120
    assert row.output_artifact_ids == ["artifact_1"]
    assert row.tool_names == ["web_search", "web_fetch"]
    assert any(event.type == "skill.completed" for event in updated.events)


def test_artifact_records_producer_invocation(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    invocation = _invocation()
    service.open_skill_invocation(mission.id, invocation)
    artifact = Artifact(
        kind="market_signal_report",
        title="Market signal report",
        summary="Signals found.",
        content="## Findings\nSignal.",
        producer_invocation_id=invocation.id,
    )
    updated = service.add_artifact(mission.id, artifact)
    assert updated.artifacts[0].producer_invocation_id == invocation.id


def test_get_invocation_round_trips_through_disk(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    invocation = _invocation()
    service.open_skill_invocation(mission.id, invocation)
    reloaded = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    assert reloaded.get_skill_invocation(mission.id, invocation.id).skill_id == "local/gtm-market-signals"


def test_close_unknown_invocation_raises(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    with pytest.raises(MissionNotFoundError):
        service.close_skill_invocation(mission.id, "skillrun_absent", outcome="success")
