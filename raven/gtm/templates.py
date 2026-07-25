"""Reusable organization templates for durable Raven missions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class WorkerTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    role: str
    label: str
    task: str
    model_tier: Literal["fast", "balanced", "premium", "judge", "local"]
    artifact_kind: str
    artifact_title: str
    tools_enabled: bool = False


class MissionTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    name_zh: str
    description: str
    description_zh: str
    capability: str
    workers: tuple[WorkerTemplate, ...]


MISSION_TEMPLATES = {
    "gtm": MissionTemplate(
        id="gtm",
        name="Go to market",
        name_zh="市场推广",
        description="Research a market, define positioning, plan execution, and evaluate the launch.",
        description_zh="研究市场、形成定位、规划执行并评估推广结果。",
        capability="go_to_market_execution",
        workers=(
            WorkerTemplate(role="market_signal_scout", label="Market Signal Scout", task="Find current market signals, audience pain points, alternatives, and evidence relevant to the objective.", model_tier="fast", artifact_kind="market_signal_report", artifact_title="Market signal report", tools_enabled=True),
            WorkerTemplate(role="positioning_strategist", label="Positioning Strategist", task="Turn the market evidence into a differentiated positioning, target audience, value proposition, and message hierarchy.", model_tier="premium", artifact_kind="positioning_brief", artifact_title="Positioning brief"),
            WorkerTemplate(role="strategy_advisor", label="Strategy Advisor", task="Challenge the positioning, identify unsupported assumptions, and recommend the highest-leverage strategic decisions.", model_tier="judge", artifact_kind="strategy_review", artifact_title="Strategy review"),
            WorkerTemplate(role="campaign_operator", label="Campaign Operator", task="Create the executable 14-day plan now. Include a channel plan, content calendar, PR/KOL and B2B outreach sequence, SEO/GEO and CRO experiments, owners, milestones, success metrics, and stop criteria. Do not defer any requested deliverable to a future run.", model_tier="balanced", artifact_kind="campaign_plan", artifact_title="Campaign execution plan"),
            WorkerTemplate(role="growth_evaluator", label="Growth Evaluator", task="Independently evaluate whether the complete plan actually delivers every Mission objective with sufficient evidence, coherence, feasibility, measurement, and risk control. Return fail or improve when any requested deliverable is missing; artifact formatting alone is never sufficient for pass.", model_tier="judge", artifact_kind="experiment_report", artifact_title="Launch evaluation"),
        ),
    ),
    "ai_science": MissionTemplate(
        id="ai_science",
        name="AI for Science",
        name_zh="AI 科研",
        description="Review evidence, form a hypothesis, design methods, and assess reproducibility.",
        description_zh="综述证据、形成假设、设计方法并评估可复现性。",
        capability="scientific_research_execution",
        workers=(
            WorkerTemplate(role="literature_scout", label="Literature Scout", task="Map the relevant literature, competing explanations, datasets, and unresolved evidence gaps.", model_tier="fast", artifact_kind="literature_map", artifact_title="Literature and evidence map", tools_enabled=True),
            WorkerTemplate(role="hypothesis_designer", label="Hypothesis Designer", task="Propose falsifiable hypotheses grounded in the evidence, with expected observations and disconfirming results.", model_tier="premium", artifact_kind="hypothesis_brief", artifact_title="Hypothesis brief"),
            WorkerTemplate(role="methods_critic", label="Methods Critic", task="Critique confounders, measurement validity, statistical assumptions, leakage, and alternative explanations.", model_tier="judge", artifact_kind="methods_review", artifact_title="Methods critique"),
            WorkerTemplate(role="experiment_planner", label="Experiment Planner", task="Design a practical experiment plan including data, controls, metrics, analysis, milestones, and stopping conditions.", model_tier="balanced", artifact_kind="experiment_plan", artifact_title="Experiment plan"),
            WorkerTemplate(role="reproducibility_evaluator", label="Reproducibility Evaluator", task="Evaluate whether the proposed work is falsifiable, auditable, reproducible, and ready for execution.", model_tier="judge", artifact_kind="reproducibility_report", artifact_title="Reproducibility evaluation"),
        ),
    ),
    "research": MissionTemplate(
        id="research",
        name="General research",
        name_zh="通用研究",
        description="Collect sources, synthesize findings, challenge claims, and deliver a decision-ready report.",
        description_zh="收集来源、综合发现、质疑结论并交付可决策报告。",
        capability="evidence_based_research",
        workers=(
            WorkerTemplate(role="source_researcher", label="Source Researcher", task="Collect authoritative sources, primary evidence, key facts, and important disagreements.", model_tier="fast", artifact_kind="source_dossier", artifact_title="Source dossier"),
            WorkerTemplate(role="synthesis_analyst", label="Synthesis Analyst", task="Synthesize the evidence into themes, causal explanations, tradeoffs, and decision-relevant findings.", model_tier="premium", artifact_kind="research_synthesis", artifact_title="Research synthesis"),
            WorkerTemplate(role="critical_reviewer", label="Critical Reviewer", task="Audit claims for weak evidence, missing counterarguments, uncertainty, and reasoning errors.", model_tier="judge", artifact_kind="critical_review", artifact_title="Critical review"),
            WorkerTemplate(role="report_writer", label="Report Writer", task="Produce a clear decision-ready report with findings, evidence, recommendations, risks, and next steps.", model_tier="balanced", artifact_kind="decision_report", artifact_title="Decision report"),
            WorkerTemplate(role="evidence_evaluator", label="Evidence Evaluator", task="Evaluate source quality, traceability, completeness, and whether the recommendations follow from the evidence.", model_tier="judge", artifact_kind="evidence_evaluation", artifact_title="Evidence evaluation"),
        ),
    ),
}


def get_template(template_id: str) -> MissionTemplate:
    try:
        return MISSION_TEMPLATES[template_id]
    except KeyError as exc:
        raise ValueError(f"unknown mission template: {template_id}") from exc


def list_templates() -> list[MissionTemplate]:
    return list(MISSION_TEMPLATES.values())


__all__ = ["MISSION_TEMPLATES", "MissionTemplate", "WorkerTemplate", "get_template", "list_templates"]
