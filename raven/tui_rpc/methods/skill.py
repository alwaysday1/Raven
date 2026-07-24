"""``skill.install`` RPC handler — install a Skill Hub bundle locally.

Downloads land under ``<workspace>/skills/hub`` (the same cache dir the
agent loop's shared client uses) so the on-disk skill registry discovers
the bundle without a restart. Install is idempotent: a ``<slug>@<version>``
cache hit skips the re-download.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from raven.tui_rpc.errors import (
    ConfigValidationError,
    NotSupportedInV01Error,
    SkillNotFoundError,
)

if TYPE_CHECKING:
    from raven.tui_rpc.dispatcher import Dispatcher

# Install downloads a zip bundle; the hub's turn-path timeout (2s default)
# is too tight for that, so give the one-shot client a higher floor.
_INSTALL_TIMEOUT_FLOOR_S = 30.0


async def skill_install(params: dict) -> dict:
    skill_id = params.get("id") if isinstance(params, dict) else None
    if not isinstance(skill_id, str) or not skill_id:
        raise ConfigValidationError(
            "skill.install params.id is required and must be a non-empty string",
            data={"field": "id", "got": repr(skill_id)},
        )

    from raven.config.raven import load_raven_config

    config = load_raven_config()
    hub_cfg = config.skill_forge.router.hub
    if not hub_cfg.endpoint:
        raise NotSupportedInV01Error(
            "Skill Hub is not configured (skillForge.router.hub.endpoint)",
        )

    from raven.skill_hub import SkillHubClient, SkillHubError

    client = SkillHubClient(
        hub_cfg.endpoint,
        api_key=hub_cfg.api_key,
        timeout_s=max(hub_cfg.timeout_s, _INSTALL_TIMEOUT_FLOOR_S),
        source=hub_cfg.source,
        cache_dir=config.base.workspace_path / "skills" / "hub",
    )
    try:
        installed = await client.install(skill_id)
    except SkillHubError as exc:
        raise SkillNotFoundError(str(exc), data={"id": skill_id}) from exc
    except Exception as exc:  # httpx transport / HTTP status errors
        raise SkillNotFoundError(
            f"Skill Hub install failed: {exc}",
            data={"id": skill_id},
        ) from exc
    finally:
        await client.aclose()

    return {
        "slug": installed["slug"],
        "version": installed["version"],
        "dir": installed["dir"],
    }


def register_skill_methods(dispatcher: "Dispatcher") -> None:
    """Register the ``skill.*`` handlers on a dispatcher instance."""
    dispatcher.register("skill.install", skill_install)


__all__ = ["skill_install", "register_skill_methods"]
