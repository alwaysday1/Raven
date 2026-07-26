from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from raven.gtm.models import Artifact, HostIdentity, SkillInvocation, UsageTotals, WorkItem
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


def test_close_invocation_rejects_an_outcome_outside_the_literal(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    invocation = _invocation()
    service.open_skill_invocation(mission.id, invocation)

    with pytest.raises(ValidationError):
        service.close_skill_invocation(mission.id, invocation.id, outcome="done")

    reloaded = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    row = reloaded.get_skill_invocation(mission.id, invocation.id)
    assert row.outcome == "running"
    assert row.finished_at is None


def test_update_work_item_rejects_a_status_outside_the_literal(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    item = WorkItem(
        role="market_signals",
        label="Market signals",
        task="Collect sourced market signals.",
        model_tier="fast",
        model="runtime-selected",
        provider="raven",
    )
    service.add_work_item(mission.id, item)

    with pytest.raises(ValidationError):
        service.update_work_item(mission.id, item.id, status="done")

    reloaded = GtmMissionService(GtmMissionStore(tmp_path / "missions.json")).get_mission(mission.id)
    assert [entry.status for entry in reloaded.work_items] == ["queued"]
    assert not any(event.type == "work_item.done" for event in reloaded.events)


def test_work_item_carries_plan_node_skill_refs_and_host(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _mission(service)
    item = WorkItem(
        role="market_signals",
        label="Market signals",
        task="Collect sourced market signals.",
        model_tier="fast",
        model="runtime-selected",
        provider="raven",
        plan_node_id="market_signals",
        skill_refs=["local/gtm-market-signals"],
    )
    updated = service.add_work_item(mission.id, item)
    assert [entry.id for entry in updated.work_items] == [item.id]
    assert updated.work_items[0].skill_refs == ["local/gtm-market-signals"]
    assert updated.work_items[0].plan_node_id == "market_signals"
    assert updated.work_items[0].attempt == 0

    ran = service.configure_work_item_runtime(
        mission.id,
        item.id,
        model="test-model",
        provider="openrouter",
        assigned_host=HostIdentity(platform="raven", label="Raven Agent Loop"),
    )
    assert ran.work_items[0].assigned_host is not None
    assert ran.work_items[0].assigned_host.label == "Raven Agent Loop"
