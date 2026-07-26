from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.skill_install import PinnedSkill, SkillPinMismatchError, verify_pinned_skill
from raven.gtm.skills import SkillResolver, content_digest
from raven.memory_engine.skill_local.registry import SkillRegistry


def _install(root: Path, name: str, body: str) -> str:
    skill_dir = root / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    text = f"---\nname: {name}\ndescription: {name}.\nversion: 2.1.0\n---\n\n{body}\n"
    (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
    return content_digest(text)


def _resolver(tmp_path: Path) -> SkillResolver:
    return SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=tmp_path / "absent"),
        catalog=SKILL_CATALOG,
    )


def test_matching_digest_verifies(tmp_path: Path) -> None:
    digest = _install(tmp_path, "content-strategy", "# Content strategy")
    verify_pinned_skill(
        _resolver(tmp_path),
        PinnedSkill(qualified_id="local/content-strategy", expected_digest=digest, installed_version="2.1.0"),
    )


def test_changed_upstream_body_raises(tmp_path: Path) -> None:
    digest = _install(tmp_path, "content-strategy", "# Content strategy")
    _install(tmp_path, "content-strategy", "# Content strategy, upstream edit")
    with pytest.raises(SkillPinMismatchError, match="local/content-strategy"):
        verify_pinned_skill(
            _resolver(tmp_path),
            PinnedSkill(qualified_id="local/content-strategy", expected_digest=digest),
        )


def test_absent_skill_raises(tmp_path: Path) -> None:
    with pytest.raises(SkillPinMismatchError, match="not installed"):
        verify_pinned_skill(
            _resolver(tmp_path),
            PinnedSkill(qualified_id="local/absent-skill", expected_digest="sha256:00"),
        )
