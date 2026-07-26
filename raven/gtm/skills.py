"""Skill resolution for Mission execution: registry facts plus Raven-side catalog metadata."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

from raven.gtm.models import StrictModel
from raven.memory_engine.skill_local.registry import SkillRegistry
from raven.memory_engine.skill_local.registry import _strip_frontmatter

RiskLevel = Literal["read", "write", "publish", "spend"]
TrustState = Literal["trusted", "reviewed", "unreviewed", "blocked"]
SkillSourceName = Literal["local", "everos", "hub", "external"]

_DIGEST_LENGTH = 32


class SkillResolutionError(RuntimeError):
    pass


class SkillCatalogEntry(StrictModel):
    capabilities: list[str] = []
    required_tools: list[str] = []
    risk_level: RiskLevel = "read"
    trust_state: TrustState = "unreviewed"


class SkillDescriptor(StrictModel):
    qualified_id: str
    name: str
    version: str | None = None
    source: SkillSourceName
    content_digest: str
    capabilities: list[str] = []
    required_tools: list[str] = []
    risk_level: RiskLevel = "read"
    trust_state: TrustState = "unreviewed"
    body: str = ""


def content_digest(text: str) -> str:
    return f"sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:_DIGEST_LENGTH]}"


def _source_name(registry_source: str) -> SkillSourceName:
    if registry_source.startswith("mirror/hub") or registry_source == "hub":
        return "hub"
    if registry_source.startswith("mirror/everos") or registry_source == "everos":
        return "everos"
    if registry_source == "external":
        return "external"
    return "local"


class SkillResolver:
    def __init__(self, registry: SkillRegistry, catalog: dict[str, SkillCatalogEntry] | None = None) -> None:
        self.registry = registry
        self.catalog = catalog or {}

    def resolve(self, name: str) -> SkillDescriptor:
        meta = self.registry.get(name)
        if meta is None:
            self.registry.invalidate_cache()
            meta = self.registry.get(name)
        if meta is None:
            raise SkillResolutionError(f"skill is not installed: {name}")
        source = _source_name(meta.source)
        qualified_id = f"{source}/{meta.name}"
        entry = self.catalog.get(qualified_id, SkillCatalogEntry())
        raw_version = meta.raw_frontmatter.get("version")
        raw_text = self._file_text(meta.path)
        return SkillDescriptor(
            qualified_id=qualified_id,
            name=meta.name,
            version=str(raw_version) if raw_version is not None else None,
            source=source,
            content_digest=content_digest(raw_text),
            capabilities=list(entry.capabilities),
            required_tools=list(entry.required_tools),
            risk_level=entry.risk_level,
            trust_state=entry.trust_state,
            # Use the registry's own frontmatter stripper (private, but reused
            # deliberately) so the body injected into a mission prompt is
            # byte-identical to the body the skill router injects elsewhere.
            body=_strip_frontmatter(raw_text),
        )

    @staticmethod
    def _file_text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillResolutionError(f"skill body is unreadable: {path}") from exc


__all__ = [
    "SkillCatalogEntry",
    "SkillDescriptor",
    "SkillResolutionError",
    "SkillResolver",
    "content_digest",
]
