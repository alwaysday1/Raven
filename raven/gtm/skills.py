"""Skill resolution for Mission execution: registry facts plus Raven-side catalog metadata."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

from raven.gtm.models import StrictModel
from raven.memory_engine.skill_local.registry import SkillRegistry, _parse_frontmatter, _strip_frontmatter

RiskLevel = Literal["read", "write", "publish", "spend"]
TrustState = Literal["trusted", "reviewed", "unreviewed", "blocked"]
SkillSourceName = Literal["local", "everos", "hub", "external"]

_DIGEST_LENGTH = 32


class SkillResolutionError(RuntimeError):
    pass


class SkillIdentityMismatchError(SkillResolutionError):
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
        self._rescanned = False

    def resolve(self, name: str) -> SkillDescriptor:
        meta = self.registry.get(name)
        if meta is None:
            # Bounded to once per resolver instance: downstream callers probe
            # for optional candidate skills that are legitimately absent, and
            # each miss would otherwise drop the whole cache and force every
            # already-resolved skill in the same loop to be rescanned. A
            # skill installed after this instance's first miss won't be seen
            # by it, which is acceptable because resolvers are short-lived
            # (built per planner / per mission runner) and stage 1 never
            # installs a skill mid-run.
            if not self._rescanned:
                self.registry.invalidate_cache()
                self._rescanned = True
                meta = self.registry.get(name)
        if meta is None:
            raise SkillResolutionError(f"skill is not installed: {name}")
        source = _source_name(meta.source)
        qualified_id = f"{source}/{meta.name}"
        entry = self.catalog.get(qualified_id, SkillCatalogEntry())
        raw_text = self._file_text(meta.path)
        raw_frontmatter = _parse_frontmatter(raw_text) or {}
        fresh_name = raw_frontmatter.get("name")
        if fresh_name and fresh_name != meta.name:
            raise SkillIdentityMismatchError(
                f"on-disk skill identity changed for {name!r}: "
                f"cached name={meta.name!r}, on-disk frontmatter name={fresh_name!r}"
            )
        raw_version = raw_frontmatter.get("version")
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
    "SkillIdentityMismatchError",
    "SkillResolutionError",
    "SkillResolver",
    "content_digest",
]
