from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.skills import (
    SkillCatalogEntry,
    SkillResolutionError,
    SkillResolver,
    content_digest,
)
from raven.memory_engine.skill_local.registry import SkillRegistry


def _write_skill(root: Path, name: str, body: str, *, version: str | None = None) -> Path:
    skill_dir = root / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    version_line = f"version: {version}\n" if version else ""
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {name} test skill.\n{version_line}---\n\n{body}\n",
        encoding="utf-8",
    )
    return skill_dir


def _resolver(tmp_path: Path, catalog: dict[str, SkillCatalogEntry] | None = None) -> SkillResolver:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=tmp_path / "absent")
    return SkillResolver(registry, catalog=catalog)


def test_resolve_returns_descriptor_with_pinned_digest(tmp_path: Path) -> None:
    _write_skill(tmp_path, "gtm-market-signals", "# Market signals\n\nCollect evidence.", version="1.2.0")
    descriptor = _resolver(tmp_path).resolve("gtm-market-signals")
    assert descriptor.qualified_id == "local/gtm-market-signals"
    assert descriptor.name == "gtm-market-signals"
    assert descriptor.version == "1.2.0"
    assert descriptor.source == "local"
    assert descriptor.content_digest.startswith("sha256:")
    assert "Collect evidence." in descriptor.body


def test_resolve_digest_changes_when_body_changes(tmp_path: Path) -> None:
    _write_skill(tmp_path, "gtm-positioning", "First body.")
    first = _resolver(tmp_path).resolve("gtm-positioning")
    _write_skill(tmp_path, "gtm-positioning", "Second body.")
    second = _resolver(tmp_path).resolve("gtm-positioning")
    assert first.content_digest != second.content_digest


def test_resolve_overlays_catalog_metadata(tmp_path: Path) -> None:
    _write_skill(tmp_path, "gtm-market-signals", "Body.")
    catalog = {
        "local/gtm-market-signals": SkillCatalogEntry(
            capabilities=["gtm.intelligence.market-signals"],
            required_tools=["web_search", "web_fetch"],
            risk_level="read",
            trust_state="trusted",
        )
    }
    descriptor = _resolver(tmp_path, catalog).resolve("gtm-market-signals")
    assert descriptor.capabilities == ["gtm.intelligence.market-signals"]
    assert descriptor.required_tools == ["web_search", "web_fetch"]
    assert descriptor.risk_level == "read"
    assert descriptor.trust_state == "trusted"


def test_resolve_defaults_to_unreviewed_without_catalog_entry(tmp_path: Path) -> None:
    _write_skill(tmp_path, "third-party-skill", "Body.")
    descriptor = _resolver(tmp_path).resolve("third-party-skill")
    assert descriptor.capabilities == []
    assert descriptor.required_tools == []
    assert descriptor.risk_level == "read"
    assert descriptor.trust_state == "unreviewed"


def test_resolve_unknown_skill_raises(tmp_path: Path) -> None:
    with pytest.raises(SkillResolutionError, match="missing-skill"):
        _resolver(tmp_path).resolve("missing-skill")


def test_content_digest_is_stable_and_prefixed() -> None:
    assert content_digest("abc") == content_digest("abc")
    assert content_digest("abc").startswith("sha256:")
    assert len(content_digest("abc")) == len("sha256:") + 32
