from __future__ import annotations

from pathlib import Path

from raven.gtm.demo import GtmDemoRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore


def test_gtm_workflow_reaches_evolution_and_cross_host_handoff(tmp_path: Path):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    runner = GtmDemoRunner(service)
    mission = runner.create()

    for expected_stage in range(1, 8):
        mission = runner.advance(mission.id)
        assert mission.metadata["demo_stage"] == expected_stage

    assert mission.status == "completed"
    assert mission.leader.platform == "claude_code"
    assert len(mission.work_items) == 5
    assert all(worker.status == "completed" for worker in mission.work_items)
    assert len(mission.artifacts) == 4
    assert mission.evaluations[-1].score_after == 0.86
    assert mission.evolutions[-1].status == "promoted"
    assert mission.evolutions[-1].benchmark_delta == 0.28
    assert mission.capabilities["market_positioning"] == "v2"
    assert mission.usage.input_tokens > 0
    assert any(event.type == "demo.completed" for event in mission.events)


def test_advancing_completed_demo_is_idempotent(tmp_path: Path):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    runner = GtmDemoRunner(service)
    mission = runner.create()
    for _ in range(7):
        mission = runner.advance(mission.id)

    event_count = len(mission.events)
    mission = runner.advance(mission.id)

    assert mission.metadata["demo_stage"] == 7
    assert len(mission.events) == event_count
