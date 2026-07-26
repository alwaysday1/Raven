from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.planner import (
    MissionPlanner,
    PlanCompilationError,
    plan_to_work_items,
)
from raven.gtm.recipes import PINNED_SKILLS, RECIPES, SKILL_CATALOG, NodeSpec, Recipe
from raven.gtm.skill_install import PinnedSkill
from raven.gtm.skills import SkillCatalogEntry, SkillResolver
from raven.memory_engine.skill_local.registry import SkillRegistry

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")

_POSITIONING_ONLY = "Refresh the Raven website positioning for AI infrastructure buyers."
_FULL_LAUNCH = "Promote Raven with an executable 14-day content, SEO, PR, and outbound launch plan."
_SEO_CONTENT_ONLY = "Plan our SEO content calendar for Q3."
_PRODUCT_POSITIONING_ONLY = "Refresh our product positioning for enterprise buyers."


def _planner(tmp_path: Path, history: dict[str, float] | None = None) -> MissionPlanner:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    return MissionPlanner(SkillResolver(registry, catalog=SKILL_CATALOG), history=history)


def test_positioning_objective_compiles_the_minimal_dag(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_1", objective=_POSITIONING_ONLY)
    assert [node.id for node in plan.nodes] == ["market_signals", "positioning", "strategy_review", "evaluation"]
    assert plan.required_artifact_kinds == [
        "market_signal_report",
        "positioning_brief",
        "strategy_review",
        "launch_evaluation",
    ]


def test_launch_objective_compiles_a_larger_dag(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_2", objective=_FULL_LAUNCH)
    node_ids = [node.id for node in plan.nodes]
    assert node_ids == [
        "market_signals",
        "positioning",
        "strategy_review",
        "content",
        "campaign",
        "evaluation",
    ]
    assert "campaign_plan" in plan.required_artifact_kinds


def test_seo_content_objective_selects_content_but_not_campaign(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_1", objective=_SEO_CONTENT_ONLY)
    node_ids = [node.id for node in plan.nodes]
    assert node_ids == ["market_signals", "positioning", "strategy_review", "content", "evaluation"]


def test_product_objective_selects_neither_optional_node(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_1", objective=_PRODUCT_POSITIONING_ONLY)
    node_ids = {node.id for node in plan.nodes}
    assert "content" not in node_ids
    assert "campaign" not in node_ids


def test_two_objectives_produce_different_dags(tmp_path: Path) -> None:
    planner = _planner(tmp_path)
    minimal = planner.compile(mission_id="mission_1", objective=_POSITIONING_ONLY)
    full = planner.compile(mission_id="mission_2", objective=_FULL_LAUNCH)
    assert len(full.nodes) > len(minimal.nodes)
    assert {node.id for node in minimal.nodes} < {node.id for node in full.nodes}


def test_evaluation_depends_on_every_producing_node(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_2", objective=_FULL_LAUNCH)
    sources = {edge.source for edge in plan.edges if edge.target == "evaluation"}
    assert sources == {"market_signals", "positioning", "strategy_review", "content", "campaign"}


def test_evaluation_input_kinds_match_every_producing_node(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_2", objective=_FULL_LAUNCH)
    evaluation = next(node for node in plan.nodes if node.id == "evaluation")
    edge_sources = {edge.source for edge in plan.edges if edge.target == "evaluation"}
    producing_kinds = {
        node.output_contract_kind for node in plan.nodes if node.id in edge_sources
    }
    assert set(evaluation.input_artifact_kinds) == producing_kinds
    assert evaluation.input_artifact_kinds == [
        "market_signal_report",
        "positioning_brief",
        "strategy_review",
        "content_plan",
        "campaign_plan",
    ]


def test_every_edge_points_at_a_selected_node(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_1", objective=_POSITIONING_ONLY)
    ids = {node.id for node in plan.nodes}
    for edge in plan.edges:
        assert edge.source in ids
        assert edge.target in ids


def test_nodes_record_their_resolved_skill_and_reason(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_1", objective=_POSITIONING_ONLY)
    signals = next(node for node in plan.nodes if node.id == "market_signals")
    assert signals.skill_refs == ["local/gtm-market-signals"]
    assert "capability match" in signals.selection_reason
    assert signals.tool_policy == "read"
    assert next(node for node in plan.nodes if node.id == "positioning").tool_policy == "none"


def test_requested_skill_only_binds_the_node_whose_capability_it_declares(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(
        mission_id="mission_1",
        objective=_FULL_LAUNCH,
        requested_skills=["local/gtm-campaign-plan"],
    )
    signals = next(node for node in plan.nodes if node.id == "market_signals")
    assert signals.skill_refs == ["local/gtm-market-signals"]
    assert "user requested" not in signals.selection_reason

    campaign = next(node for node in plan.nodes if node.id == "campaign")
    assert campaign.skill_refs == ["local/gtm-campaign-plan"]
    assert "user requested" in campaign.selection_reason


def test_requested_skill_leaves_other_nodes_untouched(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(
        mission_id="mission_1",
        objective=_FULL_LAUNCH,
        requested_skills=["local/gtm-campaign-plan"],
    )
    untouched_ids = {"market_signals", "positioning", "strategy_review", "content", "evaluation"}
    for node in plan.nodes:
        if node.id in untouched_ids:
            assert "user requested" not in node.selection_reason, node.id


def test_two_requested_skills_are_both_honoured_on_their_own_nodes(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(
        mission_id="mission_1",
        objective=_FULL_LAUNCH,
        requested_skills=["local/gtm-positioning", "local/gtm-campaign-plan"],
    )
    positioning = next(node for node in plan.nodes if node.id == "positioning")
    campaign = next(node for node in plan.nodes if node.id == "campaign")
    assert positioning.skill_refs == ["local/gtm-positioning"]
    assert "user requested" in positioning.selection_reason
    assert campaign.skill_refs == ["local/gtm-campaign-plan"]
    assert "user requested" in campaign.selection_reason


def test_missing_required_skill_fails_compilation(tmp_path: Path) -> None:
    planner = _planner(tmp_path)
    with pytest.raises(PlanCompilationError, match="local/not-installed"):
        planner.compile(
            mission_id="mission_1",
            objective=_POSITIONING_ONLY,
            requested_skills=["local/not-installed"],
        )


def test_requested_blocked_skill_fails_compilation_naming_the_skill(tmp_path: Path) -> None:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    catalog = dict(SKILL_CATALOG)
    catalog["local/gtm-content-plan"] = SkillCatalogEntry(
        capabilities=["gtm.content.seo-content"],
        risk_level="read",
        trust_state="blocked",
    )
    planner = MissionPlanner(SkillResolver(registry, catalog=catalog))

    with pytest.raises(PlanCompilationError, match="local/gtm-content-plan") as excinfo:
        planner.compile(
            mission_id="mission_1",
            objective=_POSITIONING_ONLY,
            requested_skills=["local/gtm-content-plan"],
        )
    assert "blocked" in str(excinfo.value)


def test_plan_converts_to_work_items_in_topological_order(tmp_path: Path) -> None:
    plan = _planner(tmp_path).compile(mission_id="mission_2", objective=_FULL_LAUNCH)
    items = plan_to_work_items(plan)
    assert [item.plan_node_id for item in items] == [node.id for node in plan.nodes]
    assert items[0].skill_refs == ["local/gtm-market-signals"]
    assert all(item.status == "queued" for item in items)
    assert all(item.model == "runtime-selected" for item in items)


def test_history_breaks_ties_between_candidates(tmp_path: Path) -> None:
    planner = _planner(tmp_path, history={"local/gtm-market-signals": 0.1})
    score = planner.score_skill(
        next(node for node in planner.recipe_nodes("gtm.launch.v1") if node.id == "market_signals"),
        planner.resolver.resolve("gtm-market-signals"),
    )
    better = _planner(tmp_path, history={"local/gtm-market-signals": 0.9}).score_skill(
        next(node for node in planner.recipe_nodes("gtm.launch.v1") if node.id == "market_signals"),
        planner.resolver.resolve("gtm-market-signals"),
    )
    assert better > score


def test_identity_mismatch_fails_compilation_instead_of_being_treated_as_absent(tmp_path: Path) -> None:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    resolver = SkillResolver(registry, catalog=SKILL_CATALOG)
    planner = MissionPlanner(resolver)

    skill_dir = tmp_path / "skills" / "gtm-market-signals"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: gtm-market-signals\ndescription: local override.\n---\n\nBody.\n",
        encoding="utf-8",
    )
    resolver.resolve("gtm-market-signals")
    (skill_dir / "SKILL.md").write_text(
        "---\nname: gtm-market-signals-v2\ndescription: renamed mid-flight.\n---\n\nNew body.\n",
        encoding="utf-8",
    )

    with pytest.raises(PlanCompilationError, match="identity check"):
        planner.compile(mission_id="mission_1", objective=_POSITIONING_ONLY)


def test_pinned_skill_digest_mismatch_falls_back_to_next_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    planner = _planner(tmp_path)
    monkeypatch.setitem(
        PINNED_SKILLS,
        "local/gtm-content-plan",
        PinnedSkill(qualified_id="local/gtm-content-plan", expected_digest="sha256:0000000000000000"),
    )

    plan = planner.compile(mission_id="mission_1", objective=_SEO_CONTENT_ONLY)

    content = next(node for node in plan.nodes if node.id == "content")
    assert content.skill_refs == ["local/gtm-campaign-plan"]


def test_compile_wraps_unknown_recipe_id_in_plan_compilation_error(tmp_path: Path) -> None:
    planner = _planner(tmp_path)
    with pytest.raises(PlanCompilationError, match="nonexistent-recipe") as excinfo:
        planner.compile(
            mission_id="mission_1",
            objective=_POSITIONING_ONLY,
            recipe_id="nonexistent-recipe",
        )
    assert isinstance(excinfo.value.__cause__, ValueError)


def test_compile_wraps_unknown_contract_kind_in_plan_compilation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bogus_recipe = Recipe(
        id="gtm.bogus.v1",
        capability="gtm.bogus",
        nodes=[
            NodeSpec(
                id="only_node",
                purpose="Exercise an unknown contract kind.",
                capability="gtm.intelligence.market-signals",
                contract_kind="not-a-real-contract-kind",
                candidate_skills=["local/gtm-market-signals"],
                required=True,
            )
        ],
    )
    monkeypatch.setitem(RECIPES, "gtm.bogus.v1", bogus_recipe)

    planner = _planner(tmp_path)
    with pytest.raises(PlanCompilationError, match="not-a-real-contract-kind") as excinfo:
        planner.compile(
            mission_id="mission_1",
            objective=_POSITIONING_ONLY,
            recipe_id="gtm.bogus.v1",
        )
    assert isinstance(excinfo.value.__cause__, ValueError)
