"""Persistent contracts for host-led GTM missions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class StrictModel(BaseModel):
    # validate_assignment keeps a mutation as strict as construction: every mission
    # is revalidated on every store read, so one out-of-Literal write persisted
    # through an attribute assignment would break reads for all missions.
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


HostPlatform = Literal["codex", "claude_code", "raven"]
MissionStatus = Literal["draft", "active", "paused", "completed", "failed"]
WorkItemStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
EvolutionStatus = Literal["proposed", "validated", "canary", "promoted", "rejected", "rolled_back"]


class HostIdentity(StrictModel):
    platform: HostPlatform
    label: str
    session_ref: str | None = None


class HostHandoff(StrictModel):
    from_host: HostIdentity
    to_host: HostIdentity
    reason: str
    at: str = Field(default_factory=utc_now)


class UsageTotals(StrictModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


InvocationOutcome = Literal["running", "success", "partial", "failed", "cancelled"]


class SkillInvocation(StrictModel):
    id: str = Field(default_factory=lambda: new_id("skillrun"))
    work_item_id: str
    skill_id: str
    skill_version: str | None = None
    content_digest: str
    host: HostIdentity
    model: str | None = None
    provider: str | None = None
    # Tools observed during the turn. declared_tool_names is what the skill's
    # catalog entry asks for, which is not evidence that any of them ran.
    tool_names: list[str] = Field(default_factory=list)
    declared_tool_names: list[str] = Field(default_factory=list)
    input_artifact_ids: list[str] = Field(default_factory=list)
    output_artifact_ids: list[str] = Field(default_factory=list)
    token_usage: UsageTotals = Field(default_factory=UsageTotals)
    outcome: InvocationOutcome = "running"
    started_at: str = Field(default_factory=utc_now)
    finished_at: str | None = None


class WorkItem(StrictModel):
    id: str = Field(default_factory=lambda: new_id("work"))
    role: str
    label: str
    task: str
    model_tier: Literal["fast", "balanced", "premium", "judge", "local"]
    model: str
    provider: str
    status: WorkItemStatus = "queued"
    plan_node_id: str | None = None
    skill_refs: list[str] = Field(default_factory=list)
    attempt: int = 0
    assigned_host: HostIdentity | None = None
    summary: str | None = None
    usage: UsageTotals = Field(default_factory=UsageTotals)
    created_at: str = Field(default_factory=utc_now)
    started_at: str | None = None
    completed_at: str | None = None


class Artifact(StrictModel):
    id: str = Field(default_factory=lambda: new_id("artifact"))
    kind: str
    title: str
    summary: str
    content: str
    producer_worker_id: str | None = None
    producer_invocation_id: str | None = None
    evidence: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class EvaluationResult(StrictModel):
    id: str = Field(default_factory=lambda: new_id("eval"))
    evaluator: str
    verdict: Literal["pass", "improve", "fail"]
    score_before: float | None = None
    score_after: float | None = None
    findings: list[str] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    objective_coverage: float | None = None
    evidence_quality: float | None = None
    factuality: float | None = None
    actionability: float | None = None
    cost_efficiency: float | None = None
    review_load: float | None = None
    missing_requirements: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class EvolutionProposal(StrictModel):
    id: str = Field(default_factory=lambda: new_id("evolution"))
    capability: str
    from_version: str
    to_version: str
    hypothesis: str
    evidence: list[str] = Field(default_factory=list)
    status: EvolutionStatus = "proposed"
    benchmark_delta: float | None = None
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)


class MissionEvent(StrictModel):
    id: str = Field(default_factory=lambda: new_id("event"))
    type: str
    actor: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    at: str = Field(default_factory=utc_now)


class RetryPolicy(StrictModel):
    max_attempts: int = 2


class BudgetPolicy(StrictModel):
    max_cost_usd: float = 5.0
    max_output_tokens: int = 2048
    max_tool_iterations: int = 5
    max_wall_clock_seconds: int = 1800


class PlanNode(StrictModel):
    id: str
    purpose: str
    skill_refs: list[str] = Field(default_factory=list)
    execution_mode: Literal["agent_loop", "subagent", "external_host", "deterministic_tool"] = "agent_loop"
    model_profile: str | None = None
    tool_policy: Literal["none", "read"] = "none"
    input_artifact_kinds: list[str] = Field(default_factory=list)
    output_contract_kind: str
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    timeout_seconds: int = 180
    selection_reason: str = ""


class PlanEdge(StrictModel):
    source: str
    target: str


class MissionPlan(StrictModel):
    mission_id: str
    plan_version: int = 1
    recipe_id: str
    objective_summary: str
    required_artifact_kinds: list[str] = Field(default_factory=list)
    nodes: list[PlanNode] = Field(default_factory=list)
    edges: list[PlanEdge] = Field(default_factory=list)
    budget: BudgetPolicy = Field(default_factory=BudgetPolicy)
    approval_policy: str = "publish_or_spend"
    created_at: str = Field(default_factory=utc_now)


FETCH_RETRIEVED_WITH_SUFFIX = ":fetch"


def is_fetch_retrieval(retrieved_with: str) -> bool:
    return retrieved_with.endswith(FETCH_RETRIEVED_WITH_SUFFIX)


class EvidenceRecord(StrictModel):
    id: str = Field(default_factory=lambda: new_id("evidence"))
    source_url: str
    title: str = ""
    excerpt: str = ""
    retrieved_with: str
    retrieved_at: str = Field(default_factory=utc_now)
    content_digest: str
    repeatable: bool = True
    sensitive: bool = False


class GtmMission(StrictModel):
    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_workers_key(cls, data: Any) -> Any:
        # Missions persisted before the work-item rename stored this list under "workers".
        if isinstance(data, dict) and "workers" in data and "work_items" not in data:
            data = dict(data)
            data["work_items"] = data.pop("workers")
        return data

    id: str = Field(default_factory=lambda: new_id("mission"))
    title: str
    objective: str
    brand: str
    status: MissionStatus = "active"
    leader: HostIdentity
    work_items: list[WorkItem] = Field(default_factory=list)
    plan: MissionPlan | None = None
    artifacts: list[Artifact] = Field(default_factory=list)
    evaluations: list[EvaluationResult] = Field(default_factory=list)
    evolutions: list[EvolutionProposal] = Field(default_factory=list)
    capabilities: dict[str, str] = Field(default_factory=dict)
    handoffs: list[HostHandoff] = Field(default_factory=list)
    skill_invocations: list[SkillInvocation] = Field(default_factory=list)
    evidence_records: list[EvidenceRecord] = Field(default_factory=list)
    events: list[MissionEvent] = Field(default_factory=list)
    usage: UsageTotals = Field(default_factory=UsageTotals)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)


__all__ = [
    "Artifact",
    "BudgetPolicy",
    "EvaluationResult",
    "EvidenceRecord",
    "EvolutionProposal",
    "FETCH_RETRIEVED_WITH_SUFFIX",
    "GtmMission",
    "HostHandoff",
    "HostIdentity",
    "InvocationOutcome",
    "MissionEvent",
    "MissionPlan",
    "PlanEdge",
    "PlanNode",
    "RetryPolicy",
    "SkillInvocation",
    "UsageTotals",
    "WorkItem",
    "WorkItemStatus",
    "is_fetch_retrieval",
    "new_id",
    "utc_now",
]
