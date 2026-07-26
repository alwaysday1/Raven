"""Application service shared by CLI, MCP, TUI-RPC, and Raven Web."""

from __future__ import annotations

from raven.gtm.models import (
    Artifact,
    EvaluationResult,
    EvolutionProposal,
    GtmMission,
    HostHandoff,
    HostIdentity,
    MissionEvent,
    SkillInvocation,
    UsageTotals,
    WorkerRun,
    utc_now,
)
from raven.gtm.store import GtmMissionStore, MissionNotFoundError


_EVOLUTION_TRANSITIONS = {
    "proposed": {"validated", "rejected"},
    "validated": {"canary", "promoted", "rejected"},
    "canary": {"promoted", "rejected", "rolled_back"},
    "promoted": {"rolled_back"},
    "rejected": set(),
    "rolled_back": set(),
}


class GtmMissionService:
    def __init__(self, store: GtmMissionStore | None = None) -> None:
        self.store = store or GtmMissionStore()

    def list_missions(self) -> list[GtmMission]:
        return self.store.list()

    def get_mission(self, mission_id: str) -> GtmMission:
        return self.store.get(mission_id)

    def create_mission(
        self,
        *,
        title: str,
        objective: str,
        brand: str,
        leader: HostIdentity,
        metadata: dict | None = None,
    ) -> GtmMission:
        mission = GtmMission(
            title=title,
            objective=objective,
            brand=brand,
            leader=leader,
            metadata=metadata or {},
        )
        mission.events.append(
            MissionEvent(
                type="mission.created",
                actor=leader.platform,
                message=f"{leader.label} created the mission and remains the lead agent.",
            )
        )
        return self.store.create(mission)

    def delegate_worker(self, mission_id: str, worker: WorkerRun) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.workers.append(worker)
            mission.events.append(
                MissionEvent(
                    type="worker.delegated",
                    actor=mission.leader.platform,
                    message=f"Delegated {worker.label} to {worker.model_tier} worker {worker.model}.",
                    data={"worker_id": worker.id, "role": worker.role},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def update_worker(
        self,
        mission_id: str,
        worker_id: str,
        *,
        status: str,
        summary: str | None = None,
        usage: UsageTotals | None = None,
    ) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            worker = next((item for item in mission.workers if item.id == worker_id), None)
            if worker is None:
                raise MissionNotFoundError(worker_id)
            worker.status = status
            if status == "running" and worker.started_at is None:
                worker.started_at = utc_now()
            if status in {"completed", "failed", "cancelled"}:
                worker.completed_at = utc_now()
            if summary is not None:
                worker.summary = summary
            if usage is not None:
                mission.usage.input_tokens += usage.input_tokens - worker.usage.input_tokens
                mission.usage.output_tokens += usage.output_tokens - worker.usage.output_tokens
                mission.usage.cost_usd += usage.cost_usd - worker.usage.cost_usd
                worker.usage = usage
            mission.events.append(
                MissionEvent(
                    type=f"worker.{status}",
                    actor=worker.role,
                    message=summary or f"{worker.label} is {status}.",
                    data={"worker_id": worker.id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def configure_worker_runtime(self, mission_id: str, worker_id: str, *, model: str, provider: str) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            worker = next((item for item in mission.workers if item.id == worker_id), None)
            if worker is None:
                raise MissionNotFoundError(worker_id)
            worker.model = model
            worker.provider = provider
            return mission

        return self.store.mutate(mission_id, apply)

    def prepare_mission_retry(self, mission_id: str) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            for worker in mission.workers:
                if worker.status == "completed":
                    continue
                mission.usage.input_tokens -= worker.usage.input_tokens
                mission.usage.output_tokens -= worker.usage.output_tokens
                mission.usage.cost_usd -= worker.usage.cost_usd
                worker.status = "queued"
                worker.summary = None
                worker.usage = UsageTotals()
                worker.started_at = None
                worker.completed_at = None
            mission.status = "active"
            mission.events.append(
                MissionEvent(
                    type="mission.resumed",
                    actor="raven",
                    message="Raven resumed the mission from its last durable artifact.",
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def set_mission_status(self, mission_id: str, status: str, *, message: str) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.status = status
            mission.events.append(MissionEvent(type=f"mission.{status}", actor="raven", message=message))
            return mission

        return self.store.mutate(mission_id, apply)

    def add_artifact(self, mission_id: str, artifact: Artifact) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.artifacts.append(artifact)
            mission.events.append(
                MissionEvent(
                    type="artifact.created",
                    actor=artifact.producer_worker_id or mission.leader.platform,
                    message=f"Created {artifact.title}.",
                    data={"artifact_id": artifact.id, "kind": artifact.kind},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def open_skill_invocation(self, mission_id: str, invocation: SkillInvocation) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.skill_invocations.append(invocation)
            mission.events.append(
                MissionEvent(
                    type="skill.invoked",
                    actor=invocation.host.label,
                    message=f"Invoked {invocation.skill_id} for work item {invocation.work_item_id}.",
                    data={
                        "invocation_id": invocation.id,
                        "skill_id": invocation.skill_id,
                        "content_digest": invocation.content_digest,
                    },
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def close_skill_invocation(
        self,
        mission_id: str,
        invocation_id: str,
        *,
        outcome: str,
        token_usage: UsageTotals | None = None,
        output_artifact_ids: list[str] | None = None,
        tool_names: list[str] | None = None,
    ) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            invocation = next((item for item in mission.skill_invocations if item.id == invocation_id), None)
            if invocation is None:
                raise MissionNotFoundError(invocation_id)
            invocation.outcome = outcome
            invocation.finished_at = utc_now()
            if token_usage is not None:
                invocation.token_usage = token_usage
            if output_artifact_ids is not None:
                invocation.output_artifact_ids = list(output_artifact_ids)
            if tool_names is not None:
                invocation.tool_names = list(tool_names)
            mission.events.append(
                MissionEvent(
                    type="skill.completed",
                    actor=invocation.host.label,
                    message=f"{invocation.skill_id} finished with outcome {outcome}.",
                    data={"invocation_id": invocation.id, "skill_id": invocation.skill_id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def get_skill_invocation(self, mission_id: str, invocation_id: str) -> SkillInvocation:
        mission = self.get_mission(mission_id)
        invocation = next((item for item in mission.skill_invocations if item.id == invocation_id), None)
        if invocation is None:
            raise MissionNotFoundError(invocation_id)
        return invocation

    def record_evaluation(self, mission_id: str, evaluation: EvaluationResult) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.evaluations.append(evaluation)
            mission.events.append(
                MissionEvent(
                    type="evaluation.recorded",
                    actor=evaluation.evaluator,
                    message=f"Evaluation verdict: {evaluation.verdict}.",
                    data={"evaluation_id": evaluation.id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def propose_evolution(self, mission_id: str, proposal: EvolutionProposal) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.evolutions.append(proposal)
            mission.events.append(
                MissionEvent(
                    type="evolution.proposed",
                    actor="raven",
                    message=f"Proposed {proposal.capability} {proposal.from_version} → {proposal.to_version}.",
                    data={"evolution_id": proposal.id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def set_evolution_status(
        self,
        mission_id: str,
        evolution_id: str,
        *,
        status: str,
        benchmark_delta: float | None = None,
    ) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            proposal = next((item for item in mission.evolutions if item.id == evolution_id), None)
            if proposal is None:
                raise MissionNotFoundError(evolution_id)
            if status not in _EVOLUTION_TRANSITIONS[proposal.status]:
                raise ValueError(f"invalid evolution transition: {proposal.status} -> {status}")
            if status in {"validated", "canary", "promoted"} and not proposal.evidence:
                raise ValueError("evolution requires evidence before validation or promotion")
            proposal.status = status
            proposal.updated_at = utc_now()
            if benchmark_delta is not None:
                proposal.benchmark_delta = benchmark_delta
            if status == "promoted":
                mission.capabilities[proposal.capability] = proposal.to_version
            if status == "rolled_back":
                mission.capabilities[proposal.capability] = proposal.from_version
            mission.events.append(
                MissionEvent(
                    type=f"evolution.{status}",
                    actor="raven",
                    message=f"{proposal.capability} is now {status}.",
                    data={"evolution_id": proposal.id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def handoff(self, mission_id: str, *, to_host: HostIdentity, reason: str) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            handoff = HostHandoff(from_host=mission.leader, to_host=to_host, reason=reason)
            mission.handoffs.append(handoff)
            mission.leader = to_host
            mission.events.append(
                MissionEvent(
                    type="mission.handoff",
                    actor=to_host.platform,
                    message=f"Mission leadership moved to {to_host.label} without losing organizational state.",
                    data={"reason": reason},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)


__all__ = ["GtmMissionService"]
