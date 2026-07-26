from __future__ import annotations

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
    assert required == ["market_signals", "positioning", "evaluation"]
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
