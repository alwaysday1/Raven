"""Independent mission evaluation from artifacts and evidence alone."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from raven.gtm.contracts import (
    CONTRACTS,
    ArtifactContract,
    contract_for_artifact_kind,
    extract_review_verdict,
    get_contract,
    validate_artifact,
)
from raven.gtm.models import (
    Artifact,
    EvaluationResult,
    EvidenceRecord,
    GtmMission,
    HostIdentity,
    SkillInvocation,
    UsageTotals,
)
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.spine.message import ChatType, Source
from raven.spine.turn import Origin, TurnRequest

_EVALUATION_CONTRACT_KIND = "launch_evaluation"
_EVALUATION_NODE_ID = "evaluation"
_JUDGE_TIMEOUT_SECONDS = 300
_JUDGE_MAX_WALL_CLOCK_CAP = 900
_DEFAULT_MAX_OUTPUT_TOKENS = 2048
_ARTIFACT_EXCERPT = 6000
_EVIDENCE_LIMIT = 20
# 20 records (_EVIDENCE_LIMIT) * this limit keeps the evidence block in the same
# order of magnitude as a single artifact excerpt (_ARTIFACT_EXCERPT), while
# staying long enough to hold a full sentence carrying the disputed figure.
_EVIDENCE_EXCERPT_LIMIT = 300
_MAX_FINDINGS = 8


def _elapsed_seconds(mission: GtmMission) -> float | None:
    try:
        created = datetime.fromisoformat(mission.created_at)
        updated = datetime.fromisoformat(mission.updated_at)
    except ValueError:
        return None
    return max((updated - created).total_seconds(), 0.0)


def _validator_contract(kind: str) -> ArtifactContract:
    try:
        return get_contract(kind)
    except ValueError:
        return contract_for_artifact_kind(kind)


def _validator_line(artifact: Artifact) -> str:
    report = validate_artifact(_validator_contract(artifact.kind), artifact.content)
    if report.ok:
        return f"- Artifact {artifact.id} ({artifact.kind}): ok=True"
    missing = ", ".join(report.missing_sections) or "none"
    failed = ", ".join(report.failed_validators) or "none"
    return (
        f"- Artifact {artifact.id} ({artifact.kind}): ok=False, "
        f"missing_sections=[{missing}], failed_validators=[{failed}]"
    )


def build_judge_capsule(
    *,
    objective: str,
    required_kinds: list[str],
    artifacts: list[Artifact],
    evidence: list[EvidenceRecord],
    usage_cost_usd: float,
    skill_body: str,
    elapsed_seconds: float | None = None,
) -> str:
    artifact_block = "\n\n".join(
        f"Artifact {artifact.id} ({artifact.kind}): {artifact.title}\n{artifact.content[:_ARTIFACT_EXCERPT]}"
        for artifact in artifacts
    ) or "No artifacts were produced."
    evidence_block = "\n".join(
        f"{record.id} {record.source_url} retrieved with {record.retrieved_with} at {record.retrieved_at}\n"
        f"  Excerpt: {record.excerpt[:_EVIDENCE_EXCERPT_LIMIT] or '(none recorded)'}"
        for record in evidence[:_EVIDENCE_LIMIT]
    ) or "No evidence was recorded."
    contract_block = "\n".join(
        f"- {kind}: sections {', '.join(get_contract(kind).required_sections)}"
        for kind in required_kinds
        if kind in CONTRACTS
    ) or "- None declared."
    validator_block = "\n".join(_validator_line(artifact) for artifact in artifacts) or "- No artifacts to validate."
    elapsed_line = f"{elapsed_seconds:.1f} seconds" if elapsed_seconds is not None else "unknown"
    return (
        f"--- SKILL gtm-deliverable-judge ---\n{skill_body}\n--- END SKILL ---\n\n"
        f"Mission objective: {objective}\n\n"
        f"Required deliverables: {', '.join(required_kinds) or 'none declared'}\n"
        f"Deliverable contracts:\n{contract_block}\n\n"
        f"Artifacts under review:\n{artifact_block}\n\n"
        f"Recorded evidence:\n{evidence_block}\n\n"
        f"Deterministic validator results:\n{validator_block}\n\n"
        f"Total cost so far: {usage_cost_usd:.2f} USD.\n"
        f"Elapsed mission time: {elapsed_line}.\n\n"
        "Judge only what is above. You cannot see how these artifacts were produced and must not ask for more."
    )


class IndependentJudge:
    def __init__(
        self,
        service: GtmMissionService,
        agent_loop: Any,
        *,
        resolver: SkillResolver | None = None,
        skill_name: str = "gtm-deliverable-judge",
    ) -> None:
        self.service = service
        self.agent_loop = agent_loop
        self.skill_name = skill_name
        if resolver is None:
            from raven.gtm.runner import default_resolver

            resolver = default_resolver()
        self.resolver = resolver

    async def evaluate(self, mission_id: str) -> EvaluationResult:
        mission = self.service.get_mission(mission_id)
        descriptor = self.resolver.resolve(self.skill_name)
        budget = mission.plan.budget if mission.plan is not None else None
        required_kinds = list(mission.plan.required_artifact_kinds) if mission.plan is not None else []
        judged_artifacts = [
            artifact for artifact in mission.artifacts if artifact.kind != _EVALUATION_CONTRACT_KIND
        ]
        produced_kinds = {artifact.kind for artifact in judged_artifacts}
        missing = [
            kind
            for kind in required_kinds
            if kind != _EVALUATION_CONTRACT_KIND and kind not in produced_kinds
        ]
        host = HostIdentity(platform="raven", label="Raven Independent Evaluator")
        evaluation_item = next(
            (item for item in mission.work_items if (item.plan_node_id or item.role) == _EVALUATION_NODE_ID),
            None,
        )
        if evaluation_item is not None:
            self.service.update_work_item(mission_id, evaluation_item.id, status="running")
        invocation = SkillInvocation(
            work_item_id=evaluation_item.id if evaluation_item is not None else _EVALUATION_NODE_ID,
            skill_id=descriptor.qualified_id,
            skill_version=descriptor.version,
            content_digest=descriptor.content_digest,
            host=host,
            model=getattr(self.agent_loop, "model", None),
            provider=getattr(getattr(self.agent_loop, "provider", None), "provider_name", None),
            input_artifact_ids=[artifact.id for artifact in judged_artifacts],
        )
        self.service.open_skill_invocation(mission_id, invocation)
        contract = get_contract(_EVALUATION_CONTRACT_KIND)
        # Bound the judge by the same mission budget the node path uses, rather than
        # a bare constant: the timeout follows the node formula (planner.py) and the
        # output ceiling is the larger of the mission budget and the contract floor
        # (runner.py's _produce_artifact). A mission with no compiled plan keeps the
        # previous fixed defaults.
        timeout_seconds = (
            min(budget.max_wall_clock_seconds, _JUDGE_MAX_WALL_CLOCK_CAP)
            if budget is not None
            else _JUDGE_TIMEOUT_SECONDS
        )
        base_output_tokens = budget.max_output_tokens if budget is not None else _DEFAULT_MAX_OUTPUT_TOKENS
        max_output_tokens = (
            max(base_output_tokens, contract.max_output_tokens)
            if contract.max_output_tokens is not None
            else base_output_tokens
        )
        usage_sink: dict[str, Any] = {}
        text_sink: dict[str, str] = {}
        try:
            async with asyncio.timeout(timeout_seconds):
                await self.agent_loop.run_turn(
                    TurnRequest(
                        origin=Origin.SUBAGENT,
                        source=Source(
                            channel="mission",
                            chat_id=mission_id,
                            sender_id=_EVALUATION_NODE_ID,
                            chat_type=ChatType.DM,
                        ),
                        text=build_judge_capsule(
                            objective=mission.objective,
                            required_kinds=required_kinds,
                            artifacts=judged_artifacts,
                            evidence=mission.evidence_records,
                            usage_cost_usd=mission.usage.cost_usd,
                            skill_body=descriptor.body,
                            elapsed_seconds=_elapsed_seconds(mission),
                        ),
                        conversation=(
                            f"mission:{mission_id}:evaluation:{len(mission.evaluations) + 1}"
                            f":invocation:{invocation.id}"
                        ),
                    ),
                    self._discard_event,
                    self._empty_drain,
                    stream=True,
                    usage_sink=usage_sink,
                    text_sink=text_sink,
                    max_iterations=1,
                    tools_enabled=False,
                    max_output_tokens=max_output_tokens,
                    reasoning_effort="none",
                )
            content = text_sink.get("text", "").strip()
            coverage = self._coverage(required_kinds, missing)
            verdict = self._final_verdict(
                extract_review_verdict(content),
                missing=missing,
                content=content,
                contract_ok=validate_artifact(contract, content).ok,
            )
            evaluation = EvaluationResult(
                evaluator=descriptor.qualified_id,
                verdict=verdict,
                score_after=coverage,
                findings=self._findings(content),
                metrics={
                    "artifact_count": float(len(judged_artifacts)),
                    "evidence_count": float(len(mission.evidence_records)),
                },
                objective_coverage=coverage,
                evidence_quality=1.0 if mission.evidence_records else 0.0,
                missing_requirements=missing,
            )
            self.service.record_evaluation(mission_id, evaluation)
            output_artifact_ids: list[str] = []
            if content:
                artifact = Artifact(
                    kind=contract.kind,
                    title=contract.title,
                    summary=f"Verdict: {verdict}.",
                    content=content,
                    producer_worker_id=evaluation_item.id if evaluation_item is not None else None,
                    producer_invocation_id=invocation.id,
                    evidence=[record.id for record in mission.evidence_records[:_EVIDENCE_LIMIT]]
                    or [reviewed.id for reviewed in judged_artifacts],
                )
                self.service.add_artifact(mission_id, artifact)
                output_artifact_ids.append(artifact.id)
        except TimeoutError as exc:
            self.service.close_skill_invocation(
                mission_id, invocation.id, outcome="failed", token_usage=self._usage_totals(usage_sink)
            )
            raise RuntimeError(f"evaluation exceeded the {timeout_seconds}-second execution limit") from exc
        except Exception:
            self.service.close_skill_invocation(
                mission_id, invocation.id, outcome="failed", token_usage=self._usage_totals(usage_sink)
            )
            raise
        self.service.close_skill_invocation(
            mission_id,
            invocation.id,
            outcome="success" if content else "failed",
            token_usage=self._usage_totals(usage_sink),
            output_artifact_ids=output_artifact_ids,
        )
        return evaluation

    @staticmethod
    def _usage_totals(usage_sink: dict[str, Any]) -> UsageTotals:
        return UsageTotals(
            input_tokens=int(usage_sink.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage_sink.get("completion_tokens", 0) or 0),
            cost_usd=float(usage_sink.get("cost_usd", 0.0) or 0.0),
        )

    @staticmethod
    def _coverage(required_kinds: list[str], missing: list[str]) -> float:
        expected = [kind for kind in required_kinds if kind != _EVALUATION_CONTRACT_KIND]
        if not expected:
            return 0.0
        return round((len(expected) - len(missing)) / len(expected), 2)

    @staticmethod
    def _final_verdict(stated: str | None, *, missing: list[str], content: str, contract_ok: bool) -> str:
        # A missing deliverable outranks the stated verdict so the judge cannot be
        # talked into a pass on incomplete work.
        if missing or not content:
            return "fail"
        # The contract cap only ever tightens a verdict, never loosens one: a
        # stated fail must survive formatting noise in the judge's own artifact,
        # so it is checked before the contract-validity cap below.
        if stated == "fail":
            return "fail"
        if stated is None:
            return "improve"
        if not contract_ok:
            return "improve"
        return stated

    @staticmethod
    def _findings(content: str) -> list[str]:
        return [
            line.strip().strip("-* ")
            for line in content.splitlines()
            if line.strip().startswith(("-", "*"))
        ][:_MAX_FINDINGS]

    @staticmethod
    async def _discard_event(_event: Any) -> None:
        return None

    @staticmethod
    def _empty_drain() -> list[TurnRequest]:
        return []


__all__ = ["IndependentJudge", "build_judge_capsule"]
