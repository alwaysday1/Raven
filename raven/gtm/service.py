"""Application service shared by CLI, MCP, TUI-RPC, and Raven Web."""

from __future__ import annotations

from typing import Callable

from raven.gtm.models import (
    Artifact,
    BudgetPolicy,
    EvaluationResult,
    EvidenceRecord,
    EvolutionProposal,
    GtmMission,
    HostHandoff,
    HostIdentity,
    InvocationOutcome,
    MissionEvent,
    MissionPlan,
    SkillInvocation,
    UsageTotals,
    WorkItem,
    WorkItemStatus,
    is_fetch_retrieval,
    utc_now,
)
from raven.gtm.planner import plan_to_work_items
from raven.gtm.store import GtmMissionStore, MissionHasRunningWorkItemsError, MissionNotFoundError


def _supersedes(existing: EvidenceRecord, candidate: EvidenceRecord) -> bool:
    candidate_is_fetch = is_fetch_retrieval(candidate.retrieved_with)
    existing_is_fetch = is_fetch_retrieval(existing.retrieved_with)
    if candidate_is_fetch != existing_is_fetch:
        return candidate_is_fetch
    return len(candidate.excerpt) > len(existing.excerpt)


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

    def set_mission_plan(self, mission_id: str, plan: MissionPlan) -> GtmMission:
        if plan.mission_id != mission_id:
            raise ValueError(
                f"plan is for mission {plan.mission_id!r}, cannot store it on mission {mission_id!r}"
            )

        def apply(mission: GtmMission) -> GtmMission:
            mission.plan = plan
            mission.events.append(
                MissionEvent(
                    type="mission.planned",
                    actor="raven",
                    message=f"Compiled plan version {plan.plan_version} with {len(plan.nodes)} nodes.",
                    data={
                        "plan_version": plan.plan_version,
                        "node_ids": [node.id for node in plan.nodes],
                    },
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def replace_work_items(self, mission_id: str, items: list[WorkItem]) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.work_items = list(items)
            mission.usage = UsageTotals()
            mission.events.append(
                MissionEvent(
                    type="mission.replanned",
                    actor="raven",
                    message=f"Replaced the work item set with {len(items)} plan-derived items.",
                    data={"work_item_ids": [item.id for item in items]},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def recompile_plan(
        self,
        mission_id: str,
        plan_factory: Callable[[GtmMission, int, BudgetPolicy], MissionPlan],
        *,
        budget_override: BudgetPolicy | None = None,
    ) -> GtmMission:
        mission = self.get_mission(mission_id)
        if any(item.status == "running" for item in mission.work_items):
            raise MissionHasRunningWorkItemsError(mission_id)
        previous_version = mission.plan.plan_version if mission.plan is not None else 0
        budget = budget_override or (mission.plan.budget if mission.plan is not None else BudgetPolicy())
        plan = plan_factory(mission, previous_version + 1, budget)
        self.set_mission_plan(mission_id, plan)
        return self.replace_work_items(mission_id, plan_to_work_items(plan))

    def add_work_item(self, mission_id: str, item: WorkItem) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            mission.work_items.append(item)
            mission.events.append(
                MissionEvent(
                    type="work_item.added",
                    actor=mission.leader.platform,
                    message=f"Added work item {item.label} on the {item.model_tier} tier.",
                    data={"work_item_id": item.id, "plan_node_id": item.plan_node_id, "skill_refs": item.skill_refs},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def update_work_item(
        self,
        mission_id: str,
        item_id: str,
        *,
        status: WorkItemStatus,
        summary: str | None = None,
        usage: UsageTotals | None = None,
    ) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            item = next((entry for entry in mission.work_items if entry.id == item_id), None)
            if item is None:
                raise MissionNotFoundError(item_id)
            item.status = status
            if status == "running" and item.started_at is None:
                item.started_at = utc_now()
            if status in {"completed", "failed", "cancelled"}:
                item.completed_at = utc_now()
            if summary is not None:
                item.summary = summary
            if usage is not None:
                mission.usage.input_tokens += usage.input_tokens - item.usage.input_tokens
                mission.usage.output_tokens += usage.output_tokens - item.usage.output_tokens
                mission.usage.cost_usd += usage.cost_usd - item.usage.cost_usd
                item.usage = usage
            mission.events.append(
                MissionEvent(
                    type=f"work_item.{status}",
                    actor=item.role,
                    message=summary or f"{item.label} is {status}.",
                    data={"work_item_id": item.id},
                )
            )
            return mission

        return self.store.mutate(mission_id, apply)

    def configure_work_item_runtime(
        self,
        mission_id: str,
        item_id: str,
        *,
        model: str,
        provider: str,
        assigned_host: HostIdentity | None = None,
    ) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            item = next((entry for entry in mission.work_items if entry.id == item_id), None)
            if item is None:
                raise MissionNotFoundError(item_id)
            item.model = model
            item.provider = provider
            if assigned_host is not None:
                item.assigned_host = assigned_host
            return mission

        return self.store.mutate(mission_id, apply)

    def prepare_mission_retry(self, mission_id: str) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            for item in mission.work_items:
                if item.status == "completed":
                    continue
                # A failed attempt's tokens were spent and stay on mission.usage,
                # which keeps the total equal to the sum of the invocation ledger the
                # node cards read. The item's own counter still resets, because
                # update_work_item bills the next attempt as a delta against it.
                item.status = "queued"
                item.summary = None
                item.usage = UsageTotals()
                item.attempt += 1
                item.started_at = None
                item.completed_at = None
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

    def record_evidence(self, mission_id: str, record: EvidenceRecord) -> GtmMission:
        def apply(mission: GtmMission) -> GtmMission:
            existing = next(
                (item for item in mission.evidence_records if item.source_url == record.source_url),
                None,
            )
            if existing is not None:
                if _supersedes(existing, record):
                    existing.excerpt = record.excerpt
                    existing.content_digest = record.content_digest
                    existing.retrieved_with = record.retrieved_with
                return mission
            mission.evidence_records.append(record)
            mission.events.append(
                MissionEvent(
                    type="evidence.recorded",
                    actor=record.retrieved_with,
                    message=f"Recorded evidence from {record.source_url}.",
                    data={"evidence_id": record.id, "source_url": record.source_url},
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
        outcome: InvocationOutcome,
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
