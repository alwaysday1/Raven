from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from raven.gtm.contracts import get_contract
from raven.gtm.recipes import RECIPES, SKILL_CATALOG, get_recipe
from raven.gtm.skills import SkillResolver
from raven.memory_engine.skill_local.registry import SkillRegistry

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")


def test_gtm_recipe_exposes_required_and_optional_nodes() -> None:
    recipe = get_recipe("gtm.launch.v1")
    assert recipe.capability == "gtm.launch"
    required = [node.id for node in recipe.nodes if node.required]
    optional = [node.id for node in recipe.nodes if not node.required]
    assert required == ["market_signals", "positioning", "strategy_review", "evaluation"]
    assert "campaign" in optional
    assert "content" in optional


def test_every_recipe_node_references_a_known_contract() -> None:
    for recipe in RECIPES.values():
        for node in recipe.nodes:
            assert get_contract(node.contract_kind).kind == node.contract_kind


def test_every_recipe_dependency_names_an_earlier_node() -> None:
    for recipe in RECIPES.values():
        seen: set[str] = set()
        for node in recipe.nodes:
            assert set(node.depends_on) <= seen, f"{node.id} depends on a later node"
            seen.add(node.id)


def test_first_party_candidate_skills_are_installed_and_resolvable(tmp_path: Path) -> None:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    resolver = SkillResolver(registry, catalog=SKILL_CATALOG)
    first_party = {
        candidate
        for recipe in RECIPES.values()
        for node in recipe.nodes
        for candidate in node.candidate_skills
        if candidate.startswith("local/gtm-")
    }
    assert first_party
    for qualified_id in sorted(first_party):
        descriptor = resolver.resolve(qualified_id.split("/", 1)[1])
        assert descriptor.qualified_id == qualified_id
        assert descriptor.trust_state == "trusted"
        assert descriptor.body.strip()


def test_catalog_entries_exist_for_every_first_party_candidate() -> None:
    for recipe in RECIPES.values():
        for node in recipe.nodes:
            for candidate in node.candidate_skills:
                if candidate.startswith("local/gtm-"):
                    assert candidate in SKILL_CATALOG, candidate


def test_unknown_recipe_raises() -> None:
    with pytest.raises(ValueError, match="unknown mission recipe"):
        get_recipe("gtm.absent.v1")


def test_strategy_review_is_a_required_judge_node_between_positioning_and_campaign() -> None:
    recipe = get_recipe("gtm.launch.v1")
    ids = [node.id for node in recipe.nodes]
    assert ids == ["market_signals", "positioning", "strategy_review", "content", "campaign", "evaluation"]
    gate = next(node for node in recipe.nodes if node.id == "strategy_review")
    assert gate.required
    assert gate.model_tier == "judge"
    assert gate.contract_kind == "strategy_review"
    assert gate.depends_on == ["positioning"]
    assert not gate.tools_enabled


def test_content_and_campaign_run_after_the_strategy_gate() -> None:
    recipe = get_recipe("gtm.launch.v1")
    for node_id in ("content", "campaign"):
        assert next(node for node in recipe.nodes if node.id == node_id).depends_on == ["strategy_review"]


def test_content_node_prefers_the_dedicated_content_skill() -> None:
    content = next(node for node in get_recipe("gtm.launch.v1").nodes if node.id == "content")
    assert content.candidate_skills == ["local/gtm-content-plan", "local/gtm-campaign-plan"]
    assert SKILL_CATALOG["local/gtm-content-plan"].capabilities == ["gtm.content.seo-content"]


def test_trigger_terms_match_the_planner_assumption() -> None:
    single_ascii_token = re.compile(r"^[a-z0-9']+$")
    has_ascii_word_char = re.compile(r"[a-z0-9']")
    for recipe in RECIPES.values():
        for node in recipe.nodes:
            for term in node.trigger_terms:
                lowered = term.lower()
                assert single_ascii_token.match(lowered) or not has_ascii_word_char.search(lowered), (
                    f"{recipe.id}/{node.id} trigger term {term!r} is neither a single ASCII token nor "
                    "free of ASCII word characters, so MissionPlanner._is_selected would fall back to "
                    "substring matching and could fire inside an unrelated word"
                )


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_the_judge_imports_the_resolver_factory_without_the_runner() -> None:
    judge_imports = _imported_modules(Path("raven/gtm/judge.py"))
    assert "raven.gtm.runner" not in judge_imports
    assert "raven.gtm.recipes" in judge_imports


def test_the_runner_re_exports_the_one_shared_resolver_factory() -> None:
    from raven.gtm.recipes import default_resolver
    from raven.gtm.runner import default_resolver as re_exported

    assert re_exported is default_resolver
