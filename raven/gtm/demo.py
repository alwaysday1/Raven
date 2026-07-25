"""Deterministic investor demo built on the production GTM mission ledger."""

from __future__ import annotations

from raven.gtm.models import (
    Artifact,
    EvaluationResult,
    EvolutionProposal,
    GtmMission,
    HostIdentity,
    MissionEvent,
    UsageTotals,
    WorkerRun,
)
from raven.gtm.service import GtmMissionService


class GtmDemoRunner:
    def __init__(self, service: GtmMissionService | None = None) -> None:
        self.service = service or GtmMissionService()

    def create(self) -> GtmMission:
        mission = self.service.create_mission(
            title="Promote Raven",
            objective=(
                "Show investors that Codex or Claude Code can lead a durable digital organization "
                "whose workers, artifacts, evaluations, and learned capabilities survive the host session."
            ),
            brand="Raven",
            leader=HostIdentity(platform="codex", label="Codex", session_ref="codex:investor-demo"),
            metadata={"demo": True, "demo_stage": 0, "campaign": "Raven investor launch"},
        )
        workers = [
            WorkerRun(
                role="market_signal_scout",
                label="Market Signal Scout",
                task="Find the strongest investor narrative for durable agent organizations.",
                model_tier="fast",
                model="configured:fast",
                provider="raven-router",
            ),
            WorkerRun(
                role="positioning_strategist",
                label="Positioning Strategist",
                task="Turn market signals into a differentiated Raven positioning brief.",
                model_tier="balanced",
                model="configured:balanced",
                provider="raven-router",
            ),
            WorkerRun(
                role="campaign_operator",
                label="Campaign Operator",
                task="Produce the investor launch campaign and recording-ready deliverables.",
                model_tier="fast",
                model="configured:fast",
                provider="raven-router",
            ),
            WorkerRun(
                role="strategy_advisor",
                label="Strategy Advisor",
                task="Challenge the narrative, identify risk, and make the high-judgment positioning call.",
                model_tier="premium",
                model="configured:premium",
                provider="raven-router",
            ),
            WorkerRun(
                role="growth_evaluator",
                label="Growth Evaluator",
                task="Compare the original and evolved campaign against investor-interest criteria.",
                model_tier="judge",
                model="configured:judge",
                provider="raven-router",
            ),
        ]
        for worker in workers:
            mission = self.service.delegate_worker(mission.id, worker)
        return mission

    def advance(self, mission_id: str) -> GtmMission:
        mission = self.service.get_mission(mission_id)
        stage = int(mission.metadata.get("demo_stage", 0))
        if stage >= 7:
            return mission
        handlers = {
            0: self._start_research,
            1: self._finish_research,
            2: self._advisor_decision,
            3: self._campaign_delivery,
            4: self._evaluate,
            5: self._evolve,
            6: self._handoff,
        }
        mission = handlers[stage](mission)

        def mark(updated: GtmMission) -> GtmMission:
            updated.metadata["demo_stage"] = stage + 1
            if stage == 6:
                updated.status = "completed"
            return updated

        return self.service.store.mutate(mission_id, mark)

    def _worker(self, mission: GtmMission, role: str) -> WorkerRun:
        return next(worker for worker in mission.workers if worker.role == role)

    def _start_research(self, mission: GtmMission) -> GtmMission:
        for role in ("market_signal_scout", "positioning_strategist"):
            mission = self.service.update_worker(mission.id, self._worker(mission, role).id, status="running")
        return mission

    def _finish_research(self, mission: GtmMission) -> GtmMission:
        scout = self._worker(mission, "market_signal_scout")
        mission = self.service.update_worker(
            mission.id,
            scout.id,
            status="completed",
            summary="The market is crowded with capable agents but lacks durable organizational continuity.",
            usage=UsageTotals(input_tokens=7_800, output_tokens=1_140, cost_usd=0.08),
        )
        mission = self.service.add_artifact(
            mission.id,
            Artifact(
                kind="market_signal_report",
                title="Why Agent Sessions Are Not Organizations",
                summary="Raven wins by preserving mission state, artifacts, evaluation, and learning across hosts.",
                content=(
                    "# Market signal\n\n"
                    "Codex and Claude Code are excellent leaders. The gap appears after the session ends: "
                    "campaign state, worker outputs, outcome data, and learned operating procedures fragment."
                ),
                producer_worker_id=scout.id,
                evidence=["Codex native subagents", "Claude Code subagents", "Raven mission ledger"],
            ),
        )
        strategist = self._worker(mission, "positioning_strategist")
        mission = self.service.update_worker(
            mission.id,
            strategist.id,
            status="completed",
            summary="Position Raven as the durable organization behind the best host agents.",
            usage=UsageTotals(input_tokens=10_400, output_tokens=1_760, cost_usd=0.31),
        )
        return self.service.add_artifact(
            mission.id,
            Artifact(
                kind="positioning_brief",
                title="Raven Positioning v1",
                summary="Codex leads. Raven makes the organization persist, measure, and improve.",
                content=(
                    "# Positioning\n\n"
                    "Raven does not replace Codex or Claude Code. It gives them a persistent digital organization "
                    "with model-routed workers, shared artifacts, outcome evaluation, and governed evolution."
                ),
                producer_worker_id=strategist.id,
                evidence=[mission.artifacts[-1].id],
            ),
        )

    def _advisor_decision(self, mission: GtmMission) -> GtmMission:
        advisor = self._worker(mission, "strategy_advisor")
        mission = self.service.update_worker(mission.id, advisor.id, status="running")
        mission = self.service.update_worker(
            mission.id,
            advisor.id,
            status="completed",
            summary="Lead with organizational continuity, then prove it through a live cross-host handoff.",
            usage=UsageTotals(input_tokens=6_300, output_tokens=980, cost_usd=0.74),
        )
        return self.service.add_artifact(
            mission.id,
            Artifact(
                kind="advisor_memo",
                title="Premium Advisor Decision",
                summary="Do not demo more chat. Demo continuity, evidence, and improvement.",
                content=(
                    "# Decision\n\n"
                    "The investor moment is the handoff: Codex creates and leads the mission, Raven preserves the "
                    "organization, and Claude Code resumes it with every worker, artifact, metric, and upgrade intact."
                ),
                producer_worker_id=advisor.id,
                evidence=[artifact.id for artifact in mission.artifacts],
            ),
        )

    def _campaign_delivery(self, mission: GtmMission) -> GtmMission:
        operator = self._worker(mission, "campaign_operator")
        mission = self.service.update_worker(mission.id, operator.id, status="running")
        mission = self.service.update_worker(
            mission.id,
            operator.id,
            status="completed",
            summary="Delivered the investor narrative, launch assets, and recording storyboard.",
            usage=UsageTotals(input_tokens=9_100, output_tokens=2_420, cost_usd=0.12),
        )
        return self.service.add_artifact(
            mission.id,
            Artifact(
                kind="campaign_kit",
                title="Raven Investor Launch Kit",
                summary="A recording-ready campaign built around durable agent organization.",
                content=(
                    "# Launch kit\n\n"
                    "## Headline\nRaven turns the best coding agents into a persistent digital organization.\n\n"
                    "## Demo arc\nCodex creates → workers deliver → advisor decides → evaluator measures → "
                    "Raven evolves → Claude Code takes over."
                ),
                producer_worker_id=operator.id,
                evidence=[artifact.id for artifact in mission.artifacts],
            ),
        )

    def _evaluate(self, mission: GtmMission) -> GtmMission:
        evaluator = self._worker(mission, "growth_evaluator")
        mission = self.service.update_worker(mission.id, evaluator.id, status="running")
        mission = self.service.update_worker(
            mission.id,
            evaluator.id,
            status="completed",
            summary="The durable-organization narrative outperformed the generic multi-agent pitch.",
            usage=UsageTotals(input_tokens=5_200, output_tokens=840, cost_usd=0.19),
        )
        return self.service.record_evaluation(
            mission.id,
            EvaluationResult(
                evaluator="Independent GTM Judge",
                verdict="improve",
                score_before=0.58,
                score_after=0.86,
                findings=[
                    "The new narrative clearly complements Codex and Claude Code.",
                    "Cross-host continuity creates a memorable proof point.",
                    "Artifact and cost visibility makes the demo auditable rather than theatrical.",
                ],
                metrics={"investor_clarity": 0.91, "differentiation": 0.88, "demo_credibility": 0.84},
            ),
        )

    def _evolve(self, mission: GtmMission) -> GtmMission:
        evaluation = mission.evaluations[-1]
        proposal = EvolutionProposal(
            capability="investor_positioning",
            from_version="v1",
            to_version="v2",
            hypothesis="Host-led organizational continuity is more differentiated than generic multi-agent autonomy.",
            evidence=[evaluation.id, *[artifact.id for artifact in mission.artifacts]],
        )
        mission = self.service.propose_evolution(mission.id, proposal)
        mission = self.service.set_evolution_status(
            mission.id,
            proposal.id,
            status="validated",
            benchmark_delta=0.28,
        )
        return self.service.set_evolution_status(
            mission.id,
            proposal.id,
            status="promoted",
            benchmark_delta=0.28,
        )

    def _handoff(self, mission: GtmMission) -> GtmMission:
        mission = self.service.handoff(
            mission.id,
            to_host=HostIdentity(
                platform="claude_code",
                label="Claude Code",
                session_ref="claude:investor-demo",
            ),
            reason="Demonstrate that the organization survives the original Codex session.",
        )

        def note(updated: GtmMission) -> GtmMission:
            updated.events.append(
                MissionEvent(
                    type="demo.completed",
                    actor="raven",
                    message="Claude Code resumed the same mission with the full organization intact.",
                )
            )
            return updated

        return self.service.store.mutate(mission.id, note)


__all__ = ["GtmDemoRunner"]
