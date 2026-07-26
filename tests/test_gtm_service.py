from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.models import (
    FETCH_RETRIEVED_WITH_SUFFIX,
    BudgetPolicy,
    EvidenceRecord,
    GtmMission,
    HostIdentity,
    MissionPlan,
    WorkItem,
)
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest
from raven.gtm.store import GtmMissionStore, MissionHasRunningWorkItemsError

_SEARCH = "market_signal_search"
_FETCH = f"market_signal_search{FETCH_RETRIEVED_WITH_SUFFIX}"


def _evidence(url: str, excerpt: str, retrieved_with: str) -> EvidenceRecord:
    return EvidenceRecord(
        source_url=url,
        title=url,
        excerpt=excerpt,
        retrieved_with=retrieved_with,
        content_digest=content_digest(excerpt),
    )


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


def test_record_evidence_fetch_deepens_a_prior_search(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    service.record_evidence(mission.id, _evidence("https://x.test/a", "short search snippet", _SEARCH))

    updated = service.record_evidence(
        mission.id, _evidence("https://x.test/a", "s", _FETCH)
    )

    record = next(item for item in updated.evidence_records if item.source_url == "https://x.test/a")
    assert record.excerpt == "s"
    assert record.retrieved_with == _FETCH


def test_record_evidence_search_does_not_overwrite_a_prior_fetch(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    service.record_evidence(
        mission.id,
        _evidence("https://x.test/a", "a much longer fetched page body about the topic", _FETCH),
    )

    updated = service.record_evidence(
        mission.id,
        _evidence("https://x.test/a", "a very very very long search snippet indeed", _SEARCH),
    )

    record = next(item for item in updated.evidence_records if item.source_url == "https://x.test/a")
    assert record.excerpt == "a much longer fetched page body about the topic"
    assert record.retrieved_with == _FETCH


def test_record_evidence_longer_excerpt_wins_within_the_same_method(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    service.record_evidence(mission.id, _evidence("https://x.test/a", "short", _SEARCH))

    updated = service.record_evidence(
        mission.id, _evidence("https://x.test/a", "a much longer search snippet", _SEARCH)
    )

    record = next(item for item in updated.evidence_records if item.source_url == "https://x.test/a")
    assert record.excerpt == "a much longer search snippet"


def test_record_evidence_does_not_oscillate_between_search_and_fetch(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    service.record_evidence(mission.id, _evidence("https://x.test/a", "first search snippet", _SEARCH))
    service.record_evidence(
        mission.id, _evidence("https://x.test/a", "the fetched full page body", _FETCH)
    )
    updated = service.record_evidence(
        mission.id, _evidence("https://x.test/a", "a second, later search snippet", _SEARCH)
    )

    record = next(item for item in updated.evidence_records if item.source_url == "https://x.test/a")
    assert record.excerpt == "the fetched full page body"
    assert record.retrieved_with == _FETCH


def _recompile_plan_factory(mission: GtmMission, plan_version: int, budget: BudgetPolicy) -> MissionPlan:
    return MissionPlan(
        mission_id=mission.id,
        plan_version=plan_version,
        recipe_id="gtm.launch.v1",
        objective_summary=mission.objective,
        budget=budget,
    )


def test_recompile_plan_refuses_while_a_work_item_is_running(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    item = WorkItem(role="researcher", label="Researcher", task="t", model_tier="fast", model="m", provider="p")
    service.add_work_item(mission.id, item)
    service.update_work_item(mission.id, item.id, status="running")

    with pytest.raises(MissionHasRunningWorkItemsError):
        service.recompile_plan(mission.id, _recompile_plan_factory)


def test_recompile_plan_defaults_to_version_one_and_default_budget_without_a_prior_plan(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)

    recompiled = service.recompile_plan(mission.id, _recompile_plan_factory)

    assert recompiled.plan is not None
    assert recompiled.plan.plan_version == 1
    assert recompiled.plan.budget == BudgetPolicy()


def test_recompile_plan_bumps_version_and_carries_forward_the_prior_budget(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    budget = BudgetPolicy(max_cost_usd=42.0, max_output_tokens=999, max_tool_iterations=9, max_wall_clock_seconds=222)
    service.set_mission_plan(
        mission.id,
        MissionPlan(
            mission_id=mission.id,
            plan_version=1,
            recipe_id="gtm.launch.v1",
            objective_summary=mission.objective,
            budget=budget,
        ),
    )

    recompiled = service.recompile_plan(mission.id, _recompile_plan_factory)

    assert recompiled.plan.plan_version == 2
    assert recompiled.plan.budget == budget


def test_recompile_plan_accepts_an_explicit_budget_override(tmp_path: Path) -> None:
    service = _service(tmp_path)
    mission = _create_mission(service)
    service.set_mission_plan(
        mission.id,
        MissionPlan(
            mission_id=mission.id,
            plan_version=1,
            recipe_id="gtm.launch.v1",
            objective_summary=mission.objective,
            budget=BudgetPolicy(max_cost_usd=1.0),
        ),
    )
    override = BudgetPolicy(max_cost_usd=77.0)

    recompiled = service.recompile_plan(mission.id, _recompile_plan_factory, budget_override=override)

    assert recompiled.plan.budget == override
