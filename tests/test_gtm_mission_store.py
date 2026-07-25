from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm import (
    Artifact,
    EvaluationResult,
    EvolutionProposal,
    GtmMissionService,
    GtmMissionStore,
    HostIdentity,
    UsageTotals,
    WorkerRun,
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


def test_mission_persists_host_workers_artifacts_and_usage(tmp_path: Path):
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Win investor attention with a self-evolving GTM organization",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    worker = WorkerRun(
        role="signal_scout",
        label="Market Signal Scout",
        task="Find high-signal discussions about persistent agent organizations.",
        model_tier="fast",
        model="configured:fast",
        provider="raven-router",
    )

    service.delegate_worker(mission.id, worker)
    service.update_worker(
        mission.id,
        worker.id,
        status="completed",
        summary="Found three investor-ready market signals.",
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
    assert reloaded.workers[0].status == "completed"
    assert reloaded.artifacts[0].kind == "market_signal_report"
    assert reloaded.usage.input_tokens == 2400
    assert reloaded.usage.cost_usd == 0.04


def test_evaluation_evolution_and_cross_host_handoff_survive_reload(tmp_path: Path):
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Produce the investor demo",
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
        capability="investor_positioning",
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
    assert reloaded.capabilities["investor_positioning"] == "v2"
    assert any(event.type == "mission.handoff" for event in reloaded.events)


def test_evolution_rejects_ungoverned_transition(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Improve investor positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    proposal = EvolutionProposal(
        capability="investor_positioning",
        from_version="v1",
        to_version="v2",
        hypothesis="A durable-organization narrative will improve clarity.",
        evidence=["eval_123"],
    )
    service.propose_evolution(mission.id, proposal)

    with pytest.raises(ValueError, match="invalid evolution transition"):
        service.set_evolution_status(mission.id, proposal.id, status="promoted")
