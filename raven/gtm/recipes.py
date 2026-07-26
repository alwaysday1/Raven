"""GTM mission recipes: which capabilities a goal needs, and which skills can supply them."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from raven.config.paths import get_workspace_path
from raven.gtm.models import StrictModel
from raven.gtm.skill_install import PinnedSkill
from raven.gtm.skills import SkillCatalogEntry, SkillResolver
from raven.memory_engine.skill_local.registry import SkillRegistry

ModelTier = Literal["fast", "balanced", "premium", "judge", "local"]
ExecutionMode = Literal["agent_loop", "subagent", "external_host", "deterministic_tool"]


class NodeSpec(StrictModel):
    id: str
    purpose: str
    capability: str
    contract_kind: str
    candidate_skills: list[str]
    depends_on: list[str] = []
    required: bool = False
    trigger_terms: list[str] = []
    tools_enabled: bool = False
    model_tier: ModelTier = "balanced"
    execution_mode: ExecutionMode = "agent_loop"


class Recipe(StrictModel):
    id: str
    capability: str
    nodes: list[NodeSpec]
    approval_policy: Literal["none", "publish_or_spend"] = "publish_or_spend"


SKILL_CATALOG: dict[str, SkillCatalogEntry] = {
    "local/gtm-market-signals": SkillCatalogEntry(
        capabilities=["gtm.intelligence.market-signals"],
        required_tools=["market_signal_search", "web_fetch"],
        risk_level="read",
        trust_state="trusted",
    ),
    "local/gtm-positioning": SkillCatalogEntry(
        capabilities=["gtm.strategy.positioning"],
        risk_level="read",
        trust_state="trusted",
    ),
    "local/gtm-campaign-plan": SkillCatalogEntry(
        capabilities=["gtm.strategy.launch-strategy"],
        risk_level="read",
        trust_state="trusted",
    ),
    "local/gtm-deliverable-judge": SkillCatalogEntry(
        capabilities=["gtm.governance.evaluation"],
        risk_level="read",
        trust_state="trusted",
    ),
    "local/gtm-strategy-review": SkillCatalogEntry(
        capabilities=["gtm.governance.strategy-review"],
        risk_level="read",
        trust_state="trusted",
    ),
    "local/gtm-content-plan": SkillCatalogEntry(
        capabilities=["gtm.content.seo-content"],
        risk_level="read",
        trust_state="trusted",
    ),
}


# Empty: no third-party skill has been installed through the Skill Hub yet,
# because no hub endpoint is configured in this environment
# (config.skill_forge.router.hub resolves to endpoint=None). This dict is
# where such an install's digest pin would be recorded once one exists.
PINNED_SKILLS: dict[str, PinnedSkill] = {}


RECIPES: dict[str, Recipe] = {
    "gtm.launch.v1": Recipe(
        id="gtm.launch.v1",
        capability="gtm.launch",
        nodes=[
            NodeSpec(
                id="market_signals",
                purpose="Collect sourced market signals, audience pain points, and named alternatives.",
                capability="gtm.intelligence.market-signals",
                contract_kind="market_signal_report",
                candidate_skills=["local/gtm-market-signals"],
                required=True,
                tools_enabled=True,
                model_tier="fast",
            ),
            NodeSpec(
                id="positioning",
                purpose="Turn the evidence into differentiated positioning and a message hierarchy.",
                capability="gtm.strategy.positioning",
                contract_kind="positioning_brief",
                candidate_skills=["local/gtm-positioning"],
                depends_on=["market_signals"],
                required=True,
                model_tier="premium",
            ),
            NodeSpec(
                id="strategy_review",
                purpose="Challenge the positioning and recommend the highest-leverage strategic decisions before anything is built on it.",
                capability="gtm.governance.strategy-review",
                contract_kind="strategy_review",
                candidate_skills=["local/gtm-strategy-review"],
                depends_on=["positioning"],
                required=True,
                model_tier="judge",
                execution_mode="subagent",
            ),
            NodeSpec(
                id="content",
                purpose="Plan the content and SEO assets that carry the positioning to the audience.",
                capability="gtm.content.seo-content",
                contract_kind="content_plan",
                candidate_skills=["local/gtm-content-plan", "local/gtm-campaign-plan"],
                depends_on=["strategy_review"],
                trigger_terms=["content", "seo", "geo", "blog", "内容", "文章"],
                model_tier="balanced",
            ),
            NodeSpec(
                id="campaign",
                purpose="Compile the executable 14-day launch plan with owners, experiments, and stop criteria.",
                capability="gtm.strategy.launch-strategy",
                contract_kind="campaign_plan",
                candidate_skills=["local/gtm-campaign-plan"],
                depends_on=["strategy_review"],
                trigger_terms=["launch", "campaign", "14", "outbound", "pr", "推广", "发布", "计划"],
                model_tier="balanced",
            ),
            NodeSpec(
                id="evaluation",
                purpose="Independently judge whether the artifacts deliver the objective.",
                capability="gtm.governance.evaluation",
                contract_kind="launch_evaluation",
                candidate_skills=["local/gtm-deliverable-judge"],
                depends_on=["positioning"],
                required=True,
                model_tier="judge",
                execution_mode="subagent",
            ),
        ],
    ),
}


def get_recipe(recipe_id: str) -> Recipe:
    try:
        return RECIPES[recipe_id]
    except KeyError as exc:
        raise ValueError(f"unknown mission recipe: {recipe_id}") from exc


# Lives beside the catalog it binds rather than in runner.py, so the judge can
# reach it without importing the runner that imports the judge.
def default_resolver() -> SkillResolver:
    return SkillResolver(SkillRegistry(workspace=Path(get_workspace_path())), catalog=SKILL_CATALOG)


__all__ = [
    "PINNED_SKILLS",
    "RECIPES",
    "SKILL_CATALOG",
    "ExecutionMode",
    "ModelTier",
    "NodeSpec",
    "Recipe",
    "default_resolver",
    "get_recipe",
]
