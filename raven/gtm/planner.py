"""Compile a mission objective into an executable plan of skill-backed nodes."""

from __future__ import annotations

import re

from raven.gtm.contracts import get_contract, wall_clock_timeout_seconds
from raven.gtm.models import (
    BudgetPolicy,
    MissionPlan,
    PlanEdge,
    PlanNode,
    RetryPolicy,
    WorkItem,
)
from raven.gtm.recipes import PINNED_SKILLS, NodeSpec, get_recipe
from raven.gtm.skill_install import SkillPinMismatchError, verify_pinned_skill
from raven.gtm.skills import (
    SkillDescriptor,
    SkillIdentityMismatchError,
    SkillResolutionError,
    SkillResolver,
)

_TRUST_SCORE = {"trusted": 1.0, "reviewed": 0.6, "unreviewed": 0.2, "blocked": -1.0}
_RISK_PENALTY = {"read": 0.0, "write": 0.1, "publish": 0.5, "spend": 0.5}
_DEFAULT_HISTORY = 0.5
_EVALUATION_NODE_ID = "evaluation"
_TOKEN_RE = re.compile(r"[a-z0-9']+")
_ASCII_TERM_RE = re.compile(r"^[a-z0-9']+$")


class PlanCompilationError(RuntimeError):
    pass


class MissionPlanner:
    def __init__(self, resolver: SkillResolver, *, history: dict[str, float] | None = None) -> None:
        self.resolver = resolver
        self.history = history or {}

    def recipe_nodes(self, recipe_id: str) -> list[NodeSpec]:
        return list(get_recipe(recipe_id).nodes)

    def score_skill(self, node: NodeSpec, descriptor: SkillDescriptor) -> float:
        capability_match = 1.0 if node.capability in descriptor.capabilities else 0.0
        source_trust = _TRUST_SCORE.get(descriptor.trust_state, 0.0)
        historical_success = self.history.get(descriptor.qualified_id, _DEFAULT_HISTORY)
        tool_risk = _RISK_PENALTY.get(descriptor.risk_level, 0.5)
        return capability_match + source_trust + historical_success - tool_risk

    def compile(
        self,
        *,
        mission_id: str,
        objective: str,
        recipe_id: str = "gtm.launch.v1",
        budget: BudgetPolicy | None = None,
        plan_version: int = 1,
        requested_skills: list[str] | None = None,
    ) -> MissionPlan:
        try:
            recipe = get_recipe(recipe_id)
        except ValueError as exc:
            raise PlanCompilationError(str(exc)) from exc
        budget = budget or BudgetPolicy()
        selected = [spec for spec in recipe.nodes if self._is_selected(spec, objective)]
        selected_ids = {spec.id for spec in selected}
        producing_ids = self._producing_node_ids(selected)
        requested = self._resolve_requested_skills(requested_skills)
        nodes = [
            self._compile_node(spec, recipe.nodes, selected_ids, producing_ids, budget, requested)
            for spec in selected
        ]
        return MissionPlan(
            mission_id=mission_id,
            plan_version=plan_version,
            recipe_id=recipe.id,
            objective_summary=objective.strip()[:400],
            required_artifact_kinds=[node.output_contract_kind for node in nodes],
            nodes=nodes,
            edges=self._compile_edges(selected, selected_ids, producing_ids),
            budget=budget,
            approval_policy=recipe.approval_policy,
        )

    @staticmethod
    def _producing_node_ids(selected: list[NodeSpec]) -> list[str]:
        # The judge node's inbound edges and its declared input kinds must both
        # be "every selected node except the judge itself" - defined once here
        # so the two representations (edges vs. input_artifact_kinds) cannot
        # drift apart the way they did before.
        return [spec.id for spec in selected if spec.id != _EVALUATION_NODE_ID]

    @staticmethod
    def _is_selected(spec: NodeSpec, objective: str) -> bool:
        if spec.required:
            return True
        lowered = objective.lower()
        tokens = set(_TOKEN_RE.findall(lowered))
        for term in spec.trigger_terms:
            term = term.lower()
            # A term that is one unbroken run of ASCII letters, digits, or
            # apostrophes matches against whole objective tokens, so a short term
            # like "pr" or "14" cannot fire inside an unrelated word such as
            # "product". Anything else, notably CJK terms that have no spaces to
            # tokenize on, keeps matching by plain substring. Recipe data is held
            # to that shape by test_trigger_terms_match_the_planner_assumption,
            # so a multi-word or hyphenated term cannot slip into the substring
            # branch unnoticed.
            if _ASCII_TERM_RE.match(term):
                if term in tokens:
                    return True
            elif term in lowered:
                return True
        return False

    def _compile_edges(
        self, selected: list[NodeSpec], selected_ids: set[str], producing_ids: list[str]
    ) -> list[PlanEdge]:
        edges: list[PlanEdge] = []
        for spec in selected:
            if spec.id == _EVALUATION_NODE_ID:
                edges.extend(PlanEdge(source=source, target=spec.id) for source in producing_ids)
                continue
            edges.extend(
                PlanEdge(source=source, target=spec.id)
                for source in spec.depends_on
                if source in selected_ids
            )
        return edges

    def _compile_node(
        self,
        spec: NodeSpec,
        all_specs: list[NodeSpec],
        selected_ids: set[str],
        producing_ids: list[str],
        budget: BudgetPolicy,
        requested: list[SkillDescriptor],
    ) -> PlanNode:
        qualified_id, reason = self._choose_skill(spec, requested)
        try:
            contract = get_contract(spec.contract_kind)
        except ValueError as exc:
            raise PlanCompilationError(str(exc)) from exc
        upstream = {item.id: item for item in all_specs}
        if spec.id == _EVALUATION_NODE_ID:
            input_kinds = [
                upstream[source].contract_kind for source in producing_ids if source in upstream
            ]
        else:
            input_kinds = [
                upstream[source].contract_kind
                for source in spec.depends_on
                if source in selected_ids and source in upstream
            ]
        return PlanNode(
            id=spec.id,
            purpose=spec.purpose,
            skill_refs=[qualified_id],
            execution_mode=spec.execution_mode,
            model_profile=spec.model_tier,
            tool_policy="read" if spec.tools_enabled else "none",
            input_artifact_kinds=input_kinds,
            output_contract_kind=contract.kind,
            retry_policy=RetryPolicy(),
            timeout_seconds=wall_clock_timeout_seconds(budget.max_wall_clock_seconds),
            selection_reason=reason,
        )

    def _resolve_requested_skills(self, requested_skills: list[str] | None) -> list[SkillDescriptor]:
        resolved: list[SkillDescriptor] = []
        for qualified_id in requested_skills or []:
            descriptor = self._try_resolve(qualified_id)
            if descriptor is None:
                raise PlanCompilationError(f"requested skill not installed: {qualified_id}")
            if descriptor.trust_state == "blocked":
                raise PlanCompilationError(
                    f"requested skill {qualified_id} is blocked (trust_state=blocked) "
                    "and cannot be used to satisfy an explicit request"
                )
            resolved.append(descriptor)
        return resolved

    def _choose_skill(self, spec: NodeSpec, requested: list[SkillDescriptor]) -> tuple[str, str]:
        # Each requested skill is a preferred candidate offered to any node
        # whose capability it declares - not a positional mapping onto every
        # node. A node whose capability none of the requested skills declare
        # falls back to the recipe's own candidates, exactly as if no skills
        # had been requested at all.
        matching = [descriptor for descriptor in requested if spec.capability in descriptor.capabilities]
        if matching:
            ranked = sorted(
                ((self.score_skill(spec, descriptor), descriptor) for descriptor in matching),
                key=lambda pair: (-pair[0], pair[1].qualified_id),
            )
            score, winner = ranked[0]
            return (
                winner.qualified_id,
                f"user requested {winner.qualified_id}, capability match on {spec.capability}, score {score:.2f}",
            )
        ranked: list[tuple[float, SkillDescriptor]] = []
        for candidate in spec.candidate_skills:
            descriptor = self._try_resolve(candidate)
            if descriptor is None or descriptor.trust_state == "blocked":
                continue
            ranked.append((self.score_skill(spec, descriptor), descriptor))
        if not ranked:
            raise PlanCompilationError(
                f"node {spec.id} has no installed candidate skill among {spec.candidate_skills}"
            )
        ranked.sort(key=lambda pair: (-pair[0], pair[1].qualified_id))
        score, winner = ranked[0]
        matched = spec.capability in winner.capabilities
        prefix = (
            f"capability match on {spec.capability}"
            if matched
            else f"fallback for {spec.capability} with no capability match"
        )
        return winner.qualified_id, f"{prefix}, trust {winner.trust_state}, score {score:.2f}"

    def _try_resolve(self, qualified_id: str) -> SkillDescriptor | None:
        name = qualified_id.split("/", 1)[-1]
        try:
            descriptor = self.resolver.resolve(name)
        except SkillIdentityMismatchError as exc:
            raise PlanCompilationError(f"skill {qualified_id} failed its identity check: {exc}") from exc
        except SkillResolutionError:
            return None
        if descriptor.qualified_id != qualified_id:
            return None
        pinned = PINNED_SKILLS.get(qualified_id)
        if pinned is not None:
            try:
                verify_pinned_skill(self.resolver, pinned)
            except SkillPinMismatchError:
                return None
        return descriptor


def plan_to_work_items(plan: MissionPlan) -> list[WorkItem]:
    return [
        WorkItem(
            role=node.id,
            label=node.id.replace("_", " ").title(),
            task=node.purpose,
            model_tier=node.model_profile or "balanced",
            model="runtime-selected",
            provider="raven",
            plan_node_id=node.id,
            skill_refs=list(node.skill_refs),
        )
        for node in plan.nodes
    ]


__all__ = ["MissionPlanner", "PlanCompilationError", "plan_to_work_items"]
