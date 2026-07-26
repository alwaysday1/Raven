from __future__ import annotations

import json
from pathlib import Path

import pytest

from raven.gtm import (
    Artifact,
    EvaluationResult,
    EvolutionProposal,
    GtmMission,
    GtmMissionService,
    GtmMissionStore,
    HostIdentity,
    UsageTotals,
    WorkItem,
)


def build_service(tmp_path: Path) -> GtmMissionService:
    return GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))


def test_store_honors_gtm_store_environment_override(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "shared" / "missions.json"
    monkeypatch.setenv("RAVEN_GTM_STORE", str(path))

    service = GtmMissionService()
    mission = service.create_mission(
        title="Promote Raven",
        objective="Persist the digital organization across hosts.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )

    assert path.is_file()
    assert GtmMissionService().get_mission(mission.id).id == mission.id


def test_mission_persists_host_work_items_artifacts_and_usage(tmp_path: Path):
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Build a self-evolving GTM organization",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    worker = WorkItem(
        role="signal_scout",
        label="Market Signal Scout",
        task="Find high-signal discussions about persistent agent organizations.",
        model_tier="fast",
        model="configured:fast",
        provider="raven-router",
    )

    service.add_work_item(mission.id, worker)
    service.update_work_item(
        mission.id,
        worker.id,
        status="completed",
        summary="Found three evidence-backed market signals.",
        usage=UsageTotals(input_tokens=2400, output_tokens=380, cost_usd=0.04),
    )
    service.add_artifact(
        mission.id,
        Artifact(
            kind="market_signal_report",
            title="Agent Organization Market Signals",
            summary="Persistent organizational state is the differentiation.",
            content="# Signals\n\nCodex leads; Raven persists the organization.",
            producer_worker_id=worker.id,
            evidence=["https://example.test/signal"],
        ),
    )

    reloaded = build_service(tmp_path).get_mission(mission.id)

    assert reloaded.leader.platform == "codex"
    assert reloaded.work_items[0].status == "completed"
    assert reloaded.artifacts[0].kind == "market_signal_report"
    assert reloaded.usage.input_tokens == 2400
    assert reloaded.usage.cost_usd == 0.04


def test_evaluation_evolution_and_cross_host_handoff_survive_reload(tmp_path: Path):
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Produce the launch plan",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex Desktop", session_ref="codex:demo"),
    )
    evaluation = EvaluationResult(
        evaluator="GTM Judge",
        verdict="improve",
        score_before=0.61,
        score_after=0.82,
        findings=["Lead with durable organization, not another chatbot."],
        metrics={"qualified_interest": 0.34},
    )
    proposal = EvolutionProposal(
        capability="market_positioning",
        from_version="v1",
        to_version="v2",
        hypothesis="Outcome-first positioning will improve qualified interest.",
        evidence=[evaluation.id],
    )

    service.record_evaluation(mission.id, evaluation)
    service.propose_evolution(mission.id, proposal)
    service.set_evolution_status(mission.id, proposal.id, status="validated", benchmark_delta=0.21)
    service.set_evolution_status(mission.id, proposal.id, status="promoted", benchmark_delta=0.21)
    service.handoff(
        mission.id,
        to_host=HostIdentity(platform="claude_code", label="Claude Code", session_ref="claude:demo"),
        reason="Continue the same mission in a different host agent.",
    )

    reloaded = build_service(tmp_path).get_mission(mission.id)

    assert reloaded.leader.platform == "claude_code"
    assert reloaded.handoffs[0].from_host.platform == "codex"
    assert reloaded.evolutions[0].status == "promoted"
    assert reloaded.evolutions[0].benchmark_delta == 0.21
    assert reloaded.capabilities["market_positioning"] == "v2"
    assert any(event.type == "mission.handoff" for event in reloaded.events)


def test_evolution_rejects_ungoverned_transition(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Improve market positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    proposal = EvolutionProposal(
        capability="market_positioning",
        from_version="v1",
        to_version="v2",
        hypothesis="A durable-organization narrative will improve clarity.",
        evidence=["eval_123"],
    )
    service.propose_evolution(mission.id, proposal)

    with pytest.raises(ValueError, match="invalid evolution transition"):
        service.set_evolution_status(mission.id, proposal.id, status="promoted")


def test_retry_preserves_completed_artifacts_and_resets_failed_work_items(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Deliver a verified launch plan.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    completed = WorkItem(
        role="researcher",
        label="Researcher",
        task="Collect evidence.",
        model_tier="fast",
        model="test-model",
        provider="test-provider",
    )
    failed = WorkItem(
        role="operator",
        label="Operator",
        task="Create the launch plan.",
        model_tier="balanced",
        model="test-model",
        provider="test-provider",
    )
    service.add_work_item(mission.id, completed)
    service.add_work_item(mission.id, failed)
    service.update_work_item(mission.id, completed.id, status="completed", usage=UsageTotals(input_tokens=10))
    service.update_work_item(mission.id, failed.id, status="failed", summary="timeout", usage=UsageTotals(input_tokens=20))
    service.add_artifact(
        mission.id,
        Artifact(
            kind="source_dossier",
            title="Source dossier",
            summary="Evidence collected.",
            content="# Evidence",
            producer_worker_id=completed.id,
        ),
    )

    retried = service.prepare_mission_retry(mission.id)

    assert retried.work_items[0].status == "completed"
    assert retried.work_items[0].attempt == 0
    assert retried.work_items[1].status == "queued"
    assert retried.work_items[1].summary is None
    assert retried.work_items[1].attempt == 1
    # The failed attempt's 20 tokens were really spent, so they stay on the mission
    # total; only the item's own counter resets, so the next attempt bills whole
    # instead of as a delta against the abandoned one.
    assert retried.usage.input_tokens == 30
    assert retried.work_items[1].usage.input_tokens == 0
    assert len(retried.artifacts) == 1
    assert retried.events[-1].type == "mission.resumed"


def test_store_loads_missions_without_skill_invocations(tmp_path) -> None:
    path = tmp_path / "missions.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "missions": [
                    {
                        "id": "mission_legacy",
                        "title": "Legacy",
                        "objective": "Legacy objective.",
                        "brand": "Raven",
                        "leader": {"platform": "raven", "label": "Raven"},
                        "created_at": "2026-07-01T00:00:00+00:00",
                        "updated_at": "2026-07-01T00:00:00+00:00",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    mission = GtmMissionStore(path).get("mission_legacy")
    assert mission.skill_invocations == []


def _legacy_worker(**overrides) -> dict:
    payload = {
        "id": "worker_legacy001",
        "role": "researcher",
        "label": "Researcher",
        "task": "Collect evidence.",
        "model_tier": "fast",
        "model": "test-model",
        "provider": "test-provider",
        "status": "completed",
        "summary": "Done.",
        "usage": {"input_tokens": 10, "output_tokens": 5, "cost_usd": 0.01},
        "created_at": "2026-07-01T00:00:00+00:00",
        "started_at": "2026-07-01T00:00:01+00:00",
        "completed_at": "2026-07-01T00:00:02+00:00",
    }
    payload.update(overrides)
    return payload


def _legacy_mission_payload(mission_id: str) -> dict:
    return {
        "id": mission_id,
        "title": "Legacy Mission",
        "objective": "Legacy objective.",
        "brand": "Raven",
        "leader": {"platform": "raven", "label": "Raven"},
        "workers": [_legacy_worker()],
        "created_at": "2026-07-01T00:00:00+00:00",
        "updated_at": "2026-07-01T00:00:00+00:00",
    }


def test_store_migrates_legacy_workers_key_on_load(tmp_path: Path) -> None:
    path = tmp_path / "missions.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "missions": [_legacy_mission_payload("mission_legacy_workers")],
            }
        ),
        encoding="utf-8",
    )

    mission = GtmMissionStore(path).get("mission_legacy_workers")

    assert len(mission.work_items) == 1
    work_item = mission.work_items[0]
    assert work_item.attempt == 0
    assert work_item.skill_refs == []
    assert work_item.plan_node_id is None
    assert work_item.assigned_host is None


def test_store_list_loads_legacy_and_current_missions_together(tmp_path: Path) -> None:
    path = tmp_path / "missions.json"
    current_mission = {
        "id": "mission_current",
        "title": "Current Mission",
        "objective": "Current objective.",
        "brand": "Raven",
        "leader": {"platform": "raven", "label": "Raven"},
        "work_items": [],
        "created_at": "2026-07-02T00:00:00+00:00",
        "updated_at": "2026-07-02T00:00:00+00:00",
    }
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "missions": [_legacy_mission_payload("mission_legacy_workers2"), current_mission],
            }
        ),
        encoding="utf-8",
    )

    missions = {mission.id: mission for mission in GtmMissionStore(path).list()}

    assert set(missions) == {"mission_legacy_workers2", "mission_current"}
    assert len(missions["mission_legacy_workers2"].work_items) == 1
    assert missions["mission_current"].work_items == []


def test_store_rewrites_legacy_workers_key_and_bumps_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "missions.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "missions": [_legacy_mission_payload("mission_legacy_rewrite")],
            }
        ),
        encoding="utf-8",
    )
    store = GtmMissionStore(path)

    store.mutate("mission_legacy_rewrite", lambda mission: mission)

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == 2
    raw_mission = raw["missions"][0]
    assert "work_items" in raw_mission
    assert "workers" not in raw_mission


def test_legacy_workers_validator_does_not_mutate_caller_dict() -> None:
    payload = {
        "title": "Legacy Mission",
        "objective": "Legacy objective.",
        "brand": "Raven",
        "leader": {"platform": "raven", "label": "Raven"},
        "workers": [_legacy_worker()],
    }

    GtmMission.model_validate(payload)

    assert "workers" in payload
    assert "work_items" not in payload
