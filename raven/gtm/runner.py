"""Plan-driven mission execution: resolve a skill per node, validate, and record the invocation."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from typing import Any

from raven.gtm.contracts import (
    ArtifactContract,
    ContractReport,
    get_contract,
    output_token_ceiling,
    validate_artifact,
)
from raven.gtm.judge import IndependentJudge
from raven.gtm.models import (
    Artifact,
    EvaluationResult,
    EvolutionProposal,
    HostIdentity,
    PlanNode,
    SkillInvocation,
    UsageTotals,
    WorkItem,
)
from raven.gtm.recipes import default_resolver, get_recipe
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import (
    SkillDescriptor,
    SkillIdentityMismatchError,
    SkillResolutionError,
    SkillResolver,
)
from raven.spine.events import ToolEvent, ToolPhase
from raven.spine.message import ChatType, Source
from raven.spine.turn import Origin, TurnRequest

_URL_RE = re.compile(r"https?://[^\s<>)\]}'\"]+")
_EVALUATION_NODE_ID = "evaluation"
_TIER_TOOL_BUDGET = {"fast": 5, "balanced": 4, "premium": 3, "judge": 3}
_REPAIR_MAX_OUTPUT_TOKENS = 3072
_REPAIR_MAX_ITERATIONS = 2


def build_node_capsule(
    *,
    objective: str,
    node: PlanNode,
    descriptor: SkillDescriptor,
    contract: ArtifactContract,
    input_artifacts: list[Artifact],
) -> str:
    prior = "\n\n".join(
        f"Artifact {artifact.id} ({artifact.kind}): {artifact.title}\n{artifact.content[:4000]}"
        for artifact in input_artifacts
    ) or "No prior artifacts."
    tool_guidance = (
        "Use Raven tools when they improve evidence quality. Prioritize primary sources and stop searching once the "
        "evidence supports a decision."
        if node.tool_policy == "read"
        else "Do not call tools. Work only from the mission objective and the prior artifacts."
    )
    rubric = "\n".join(f"- {item}" for item in contract.acceptance_rubric) or "- None beyond the skill's own rules."
    return (
        f"You are executing the {node.id} node of a Raven durable Mission.\n\n"
        f"Mission objective: {objective}\n"
        f"Node purpose: {node.purpose}\n\n"
        f"Follow this skill exactly. It is the authority on method and output format.\n\n"
        f"--- SKILL {descriptor.qualified_id} ({descriptor.content_digest}) ---\n"
        f"{descriptor.body}\n"
        f"--- END SKILL ---\n\n"
        f"Prior artifacts:\n{prior}\n\n"
        f"Deliverable contract {contract.kind} requires these H2 sections in order: "
        f"{', '.join(contract.required_sections)}.\n"
        f"Acceptance rubric:\n{rubric}\n\n"
        f"{tool_guidance}"
    )


def build_repair_capsule(
    *,
    objective: str,
    node: PlanNode,
    contract: ArtifactContract,
    report: ContractReport,
    draft: str,
) -> str:
    missing = ", ".join(report.missing_sections) or "none"
    failed = ", ".join(report.failed_validators) or "none"
    return (
        f"You are repairing the {node.id} artifact for this Mission.\n\n"
        f"Mission objective: {objective}\n"
        f"Node purpose: {node.purpose}\n\n"
        f"Incomplete draft:\n{draft[:5000]}\n\n"
        f"Missing required sections: {missing}.\n"
        f"Failed deterministic validators: {failed}.\n\n"
        f"Rewrite the complete artifact using only the draft and the mission objective. Do not call tools and do not "
        f"add new factual claims. Return exactly these H2 sections in order: {', '.join(contract.required_sections)}. "
        "Keep every source URL already present in the draft, mark unsupported claims as assumptions, and never claim "
        "an external action was executed. Return only the artifact and finish every section."
    )


class RavenMissionRunner:
    def __init__(
        self,
        service: GtmMissionService,
        agent_loop: Any,
        *,
        resolver: SkillResolver | None = None,
    ) -> None:
        self.service = service
        self.agent_loop = agent_loop
        self.resolver = resolver or default_resolver()

    async def run(self, mission_id: str) -> None:
        mission = self.service.get_mission(mission_id)
        if mission.plan is None:
            self.service.set_mission_status(
                mission_id,
                "failed",
                message="Mission has no compiled plan; compile the plan before running.",
            )
            return
        self.service.set_mission_status(mission_id, "active", message="Raven started the mission execution.")
        nodes = {node.id: node for node in mission.plan.nodes}
        try:
            for item in self.service.get_mission(mission_id).work_items:
                if item.status == "completed" or self._is_evaluation_item(item):
                    continue
                node = nodes.get(item.plan_node_id or item.role)
                if node is None:
                    raise RuntimeError(f"work item {item.label} has no plan node")
                await self._execute_node(mission_id, item.id, node)
            evaluation_item = next(
                (item for item in self.service.get_mission(mission_id).work_items if self._is_evaluation_item(item)),
                None,
            )
            if evaluation_item is not None:
                self.service.update_work_item(mission_id, evaluation_item.id, status="running")
            evaluation = await IndependentJudge(
                self.service,
                self.agent_loop,
                resolver=self.resolver,
            ).evaluate(mission_id)
            self._close_evaluation_item(mission_id, evaluation)
            if evaluation.verdict == "pass":
                self._propose_evolution(mission_id, self._capability(mission.plan.recipe_id), evaluation)
            self.service.set_mission_status(
                mission_id,
                "completed",
                message="Raven completed the mission and preserved every deliverable.",
            )
        except Exception as exc:
            self._fail(mission_id, exc)

    async def _execute_node(self, mission_id: str, work_item_id: str, node: PlanNode) -> None:
        mission = self.service.get_mission(mission_id)
        item = next(entry for entry in mission.work_items if entry.id == work_item_id)
        try:
            descriptor = self._resolve_node_skill(node)
        except Exception as exc:
            self.service.update_work_item(mission_id, item.id, status="failed", summary=str(exc))
            raise
        contract = get_contract(node.output_contract_kind)
        host = HostIdentity(platform="raven", label="Raven Agent Loop")
        provider = self._provider_name()
        self.service.configure_work_item_runtime(
            mission_id,
            item.id,
            model=self.agent_loop.model,
            provider=provider,
            assigned_host=host,
        )
        self.service.update_work_item(mission_id, item.id, status="running")
        invocation = SkillInvocation(
            work_item_id=item.id,
            skill_id=descriptor.qualified_id,
            skill_version=descriptor.version,
            content_digest=descriptor.content_digest,
            host=host,
            model=self.agent_loop.model,
            provider=provider,
            declared_tool_names=list(descriptor.required_tools),
            input_artifact_ids=[
                artifact.id for artifact in mission.artifacts if artifact.kind in node.input_artifact_kinds
            ],
        )
        self.service.open_skill_invocation(mission_id, invocation)
        tool_sink: list[str] = []
        usage_sink: dict[str, Any] = {}
        try:
            content = await self._produce_artifact(
                mission_id, node, descriptor, contract, invocation, usage_sink, tool_sink
            )
        except Exception as exc:
            # A node that burned tokens before failing still owes them to the
            # ledger, so the sink is owned here rather than inside the turn.
            failed_usage = self._usage_totals(usage_sink)
            self.service.close_skill_invocation(
                mission_id,
                invocation.id,
                outcome="failed",
                token_usage=failed_usage,
                tool_names=self._called_tools(tool_sink),
            )
            self.service.update_work_item(
                mission_id,
                item.id,
                status="failed",
                summary=str(exc),
                usage=failed_usage,
            )
            raise
        usage = self._usage_totals(usage_sink)
        artifact = Artifact(
            kind=contract.kind,
            title=contract.title,
            summary=self._summary(content),
            content=content,
            producer_worker_id=item.id,
            producer_invocation_id=invocation.id,
            evidence=self._evidence_refs(content, invocation.input_artifact_ids),
        )
        self.service.add_artifact(mission_id, artifact)
        self.service.close_skill_invocation(
            mission_id,
            invocation.id,
            outcome="success",
            token_usage=usage,
            output_artifact_ids=[artifact.id],
            tool_names=self._called_tools(tool_sink),
        )
        self.service.update_work_item(
            mission_id,
            item.id,
            status="completed",
            summary=artifact.summary,
            usage=usage,
        )

    async def _produce_artifact(
        self,
        mission_id: str,
        node: PlanNode,
        descriptor: SkillDescriptor,
        contract: ArtifactContract,
        invocation: SkillInvocation,
        usage_sink: dict[str, Any],
        tool_sink: list[str],
    ) -> str:
        mission = self.service.get_mission(mission_id)
        budget = mission.plan.budget if mission.plan is not None else None
        base_output_tokens = budget.max_output_tokens if budget is not None else 2048
        max_output_tokens = output_token_ceiling(base_output_tokens, contract)
        max_iterations = self._iteration_budget(node, budget)
        text_sink: dict[str, str] = {}
        await self._run_turn(
            mission_id=mission_id,
            node=node,
            conversation=f"mission:{mission_id}:node:{node.id}:invocation:{invocation.id}",
            extra_tools=self._signal_tools(mission_id, node),
            text=build_node_capsule(
                objective=mission.objective,
                node=node,
                descriptor=descriptor,
                contract=contract,
                input_artifacts=[
                    artifact for artifact in mission.artifacts if artifact.id in invocation.input_artifact_ids
                ],
            ),
            usage_sink=usage_sink,
            text_sink=text_sink,
            tool_sink=tool_sink,
            max_iterations=max_iterations,
            tools_enabled=node.tool_policy == "read",
            max_output_tokens=max_output_tokens,
            timeout_seconds=node.timeout_seconds,
        )
        content = text_sink.get("text", "").strip()
        if not content:
            raise RuntimeError(f"{node.id} returned no artifact content")
        report = validate_artifact(contract, content)
        if not report.ok:
            repair_usage: dict[str, Any] = {}
            repair_text: dict[str, str] = {}
            await self._run_turn(
                mission_id=mission_id,
                node=node,
                conversation=f"mission:{mission_id}:node:{node.id}:invocation:{invocation.id}:repair",
                extra_tools=[],
                text=build_repair_capsule(
                    objective=mission.objective,
                    node=node,
                    contract=contract,
                    report=report,
                    draft=content,
                ),
                usage_sink=repair_usage,
                text_sink=repair_text,
                tool_sink=tool_sink,
                max_iterations=_REPAIR_MAX_ITERATIONS,
                tools_enabled=False,
                max_output_tokens=min(max_output_tokens, _REPAIR_MAX_OUTPUT_TOKENS),
                timeout_seconds=node.timeout_seconds,
            )
            self._merge_usage(usage_sink, repair_usage)
            repaired = repair_text.get("text", "").strip()
            if not repaired or not validate_artifact(contract, repaired).ok:
                raise RuntimeError(f"{node.id} returned an artifact that fails contract {contract.kind}")
            content = repaired
        return content

    async def _run_turn(
        self,
        *,
        mission_id: str,
        node: PlanNode,
        conversation: str,
        text: str,
        usage_sink: dict[str, Any],
        text_sink: dict[str, str],
        tool_sink: list[str],
        extra_tools: list[Any],
        max_iterations: int,
        tools_enabled: bool,
        max_output_tokens: int,
        timeout_seconds: int,
    ) -> None:
        try:
            async with asyncio.timeout(timeout_seconds):
                await self.agent_loop.run_turn(
                    TurnRequest(
                        origin=Origin.SUBAGENT,
                        source=Source(
                            channel="mission",
                            chat_id=mission_id,
                            sender_id=node.id,
                            chat_type=ChatType.DM,
                        ),
                        text=text,
                        conversation=conversation,
                    ),
                    self._tool_recorder(tool_sink),
                    self._empty_drain,
                    stream=True,
                    usage_sink=usage_sink,
                    text_sink=text_sink,
                    max_iterations=max_iterations,
                    tools_enabled=tools_enabled,
                    max_output_tokens=max_output_tokens,
                    reasoning_effort=None if tools_enabled else "none",
                    extra_tools=extra_tools,
                )
        except TimeoutError as exc:
            raise RuntimeError(f"{node.id} exceeded the {timeout_seconds}-second execution limit") from exc

    def _signal_tools(self, mission_id: str, node: PlanNode) -> list[Any]:
        if node.tool_policy != "read":
            return []
        from raven.gtm.adapters.signal import build_signal_tools

        registry = getattr(self.agent_loop, "tools", None)
        return build_signal_tools(
            self.service,
            mission_id,
            # Wrap the loop's own web tools so the mission search inherits the
            # host's configured API keys and proxy instead of an unconfigured pair.
            search_tool=registry.get("web_search") if registry is not None else None,
            fetch_tool=registry.get("web_fetch") if registry is not None else None,
        )

    def _resolve_node_skill(self, node: PlanNode) -> SkillDescriptor:
        for qualified_id in node.skill_refs:
            try:
                descriptor = self.resolver.resolve(qualified_id.split("/", 1)[-1])
            # An identity mismatch means the on-disk skill was renamed after the
            # plan pinned it, which is a provenance failure rather than a missing
            # candidate to fall past.
            except SkillIdentityMismatchError:
                raise
            except SkillResolutionError:
                continue
            if descriptor.qualified_id == qualified_id:
                return descriptor
        raise RuntimeError(f"node {node.id} has no resolvable skill among {node.skill_refs}")

    def _fail(self, mission_id: str, exc: Exception) -> None:
        mission = self.service.get_mission(mission_id)
        running = next((item for item in mission.work_items if item.status == "running"), None)
        if running is not None:
            self.service.update_work_item(mission_id, running.id, status="failed", summary=str(exc))
        self.service.set_mission_status(mission_id, "failed", message=f"Mission execution failed: {exc}")

    def _close_evaluation_item(self, mission_id: str, evaluation: EvaluationResult) -> None:
        mission = self.service.get_mission(mission_id)
        item = next((entry for entry in mission.work_items if self._is_evaluation_item(entry)), None)
        if item is None:
            return
        invocation = next(
            (row for row in reversed(mission.skill_invocations) if row.work_item_id == item.id),
            None,
        )
        if invocation is not None:
            self.service.configure_work_item_runtime(
                mission_id,
                item.id,
                model=invocation.model or self.agent_loop.model,
                provider=invocation.provider or self._provider_name(),
                assigned_host=invocation.host,
            )
        self.service.update_work_item(
            mission_id,
            item.id,
            status="completed",
            summary=f"Verdict: {evaluation.verdict}.",
            usage=invocation.token_usage if invocation is not None else None,
        )

    def _propose_evolution(self, mission_id: str, capability: str, evaluation: EvaluationResult) -> None:
        mission = self.service.get_mission(mission_id)
        from_version = mission.capabilities.get(capability, "v1")
        self.service.propose_evolution(
            mission_id,
            EvolutionProposal(
                capability=capability,
                from_version=from_version,
                to_version=self._next_version(from_version),
                hypothesis="The verified execution pattern may improve future missions if it survives replay and canary evaluation.",
                evidence=[evaluation.id, *[artifact.id for artifact in mission.artifacts]],
            ),
        )

    @staticmethod
    def _capability(recipe_id: str) -> str:
        # A capability outlives the recipe version that implements it, so the
        # evolution ledger keys promotion history on it, not on the versioned id.
        try:
            return get_recipe(recipe_id).capability
        except ValueError:
            return recipe_id

    def _provider_name(self) -> str:
        return getattr(
            self.agent_loop.provider,
            "provider_name",
            type(self.agent_loop.provider).__name__,
        )

    @staticmethod
    def _is_evaluation_item(item: WorkItem) -> bool:
        return (item.plan_node_id or item.role) == _EVALUATION_NODE_ID

    @staticmethod
    def _iteration_budget(node: PlanNode, budget: Any) -> int:
        if node.tool_policy != "read":
            return 1
        ceiling = getattr(budget, "max_tool_iterations", 5)
        return min(ceiling, _TIER_TOOL_BUDGET.get(node.model_profile or "balanced", 3))

    @staticmethod
    def _usage_totals(usage_sink: dict[str, Any]) -> UsageTotals:
        return UsageTotals(
            input_tokens=int(usage_sink.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage_sink.get("completion_tokens", 0) or 0),
            cost_usd=float(usage_sink.get("cost_usd", 0.0) or 0.0),
        )

    @staticmethod
    def _merge_usage(target: dict[str, Any], addition: dict[str, Any]) -> None:
        for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cost_usd"):
            target[key] = (target.get(key, 0) or 0) + (addition.get(key, 0) or 0)

    @staticmethod
    def _evidence_refs(content: str, input_artifact_ids: list[str]) -> list[str]:
        refs = list(input_artifact_ids)
        refs.extend(url.rstrip(".,;:!?") for url in _URL_RE.findall(content))
        return list(dict.fromkeys(refs))

    @staticmethod
    def _summary(content: str) -> str:
        for line in content.splitlines():
            if line.lstrip().startswith("#"):
                continue
            cleaned = line.strip().lstrip("#*- ").strip()
            if cleaned:
                return cleaned[:240]
        return "Artifact completed."

    @staticmethod
    def _next_version(version: str) -> str:
        if version.startswith("v") and version[1:].isdigit():
            return f"v{int(version[1:]) + 1}"
        return "v2"

    @staticmethod
    def _tool_recorder(sink: list[str]) -> Callable[[Any], Awaitable[None]]:
        async def record(event: Any) -> None:
            if isinstance(event, ToolEvent) and event.phase == ToolPhase.START and event.name:
                sink.append(event.name)

        return record

    @staticmethod
    def _called_tools(sink: list[str]) -> list[str]:
        return list(dict.fromkeys(sink))

    @staticmethod
    def _empty_drain() -> list[TurnRequest]:
        return []


AgentLoopFactory = Callable[[], Any]


__all__ = [
    "AgentLoopFactory",
    "RavenMissionRunner",
    "build_node_capsule",
    "build_repair_capsule",
    "default_resolver",
]
