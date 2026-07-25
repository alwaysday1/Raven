"""GTM Mission RPC handlers for Raven Web and other local clients."""

from __future__ import annotations

from typing import TYPE_CHECKING

from raven.gtm.demo import GtmDemoRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.store import MissionNotFoundError
from raven.tui_rpc.errors import ConfigValidationError

if TYPE_CHECKING:
    from raven.tui_rpc.dispatcher import Dispatcher


def _service() -> GtmMissionService:
    return GtmMissionService()


def _mission_id(params: dict) -> str:
    mission_id = params.get("mission_id")
    if not isinstance(mission_id, str) or not mission_id.strip():
        raise ConfigValidationError("mission_id must be a non-empty string")
    return mission_id.strip()


async def gtm_list(params: dict, *, service: GtmMissionService | None = None) -> dict:
    del params
    missions = (service or _service()).list_missions()
    return {"missions": [mission.model_dump(mode="json") for mission in missions]}


async def gtm_get(params: dict, *, service: GtmMissionService | None = None) -> dict:
    mission_id = _mission_id(params)
    try:
        mission = (service or _service()).get_mission(mission_id)
    except MissionNotFoundError as exc:
        raise ConfigValidationError(
            "GTM mission was not found",
            data={"mission_id": mission_id},
        ) from exc
    return {"mission": mission.model_dump(mode="json")}


async def gtm_demo_create(params: dict, *, service: GtmMissionService | None = None) -> dict:
    del params
    mission = GtmDemoRunner(service or _service()).create()
    return {"mission": mission.model_dump(mode="json")}


async def gtm_demo_advance(params: dict, *, service: GtmMissionService | None = None) -> dict:
    mission_id = _mission_id(params)
    steps = params.get("steps", 1)
    if isinstance(steps, bool) or not isinstance(steps, int) or not 1 <= steps <= 7:
        raise ConfigValidationError("steps must be an integer between 1 and 7")
    runner = GtmDemoRunner(service or _service())
    try:
        mission = runner.service.get_mission(mission_id)
        for _ in range(steps):
            mission = runner.advance(mission.id)
            if mission.metadata.get("demo_stage") == 7:
                break
    except MissionNotFoundError as exc:
        raise ConfigValidationError(
            "GTM mission was not found",
            data={"mission_id": mission_id},
        ) from exc
    return {"mission": mission.model_dump(mode="json")}


def register_gtm_methods(dispatcher: "Dispatcher") -> None:
    dispatcher.register("gtm.list", gtm_list)
    dispatcher.register("gtm.get", gtm_get)
    dispatcher.register("gtm.demo.create", gtm_demo_create)
    dispatcher.register("gtm.demo.advance", gtm_demo_advance)


__all__ = [
    "gtm_demo_advance",
    "gtm_demo_create",
    "gtm_get",
    "gtm_list",
    "register_gtm_methods",
]
