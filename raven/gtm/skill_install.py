"""Digest pinning for installed third-party skills."""

from __future__ import annotations

from raven.gtm.models import StrictModel
from raven.gtm.skills import SkillResolutionError, SkillResolver


class SkillPinMismatchError(RuntimeError):
    pass


class PinnedSkill(StrictModel):
    qualified_id: str
    expected_digest: str
    installed_version: str | None = None
    provenance_url: str | None = None
    license: str | None = None


def verify_pinned_skill(resolver: SkillResolver, pinned: PinnedSkill) -> None:
    name = pinned.qualified_id.split("/", 1)[-1]
    try:
        descriptor = resolver.resolve(name)
    except SkillResolutionError as exc:
        raise SkillPinMismatchError(f"{pinned.qualified_id} is not installed") from exc
    if descriptor.content_digest != pinned.expected_digest:
        raise SkillPinMismatchError(
            f"{pinned.qualified_id} digest changed: pinned {pinned.expected_digest}, "
            f"on disk {descriptor.content_digest}"
        )


__all__ = ["PinnedSkill", "SkillPinMismatchError", "verify_pinned_skill"]
