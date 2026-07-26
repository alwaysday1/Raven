from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.models import FETCH_RETRIEVED_WITH_SUFFIX, EvidenceRecord, HostIdentity, MissionPlan
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest
from raven.gtm.store import GtmMissionStore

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
