"""GTM Mission RPC handlers for Raven Web and other local clients."""

from __future__ import annotations

import asyncio
import base64
from typing import TYPE_CHECKING

from raven.gtm.activity import GtmMissionActivityReader
from raven.gtm.demo import GtmDemoRunner
from raven.gtm.evidence import EvidenceNotFoundError, EvidenceValidationError, GtmEvidenceStore
from raven.gtm.models import BudgetPolicy, GtmMission, HostIdentity, MissionPlan
from raven.gtm.planner import MissionPlanner, PlanCompilationError, plan_to_work_items
from raven.gtm.runner import AgentLoopFactory, RavenMissionRunner, default_resolver
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import MissionHasRunningWorkItemsError, MissionNotFoundError
from raven.gtm.templates import get_template, list_templates
from raven.tui_rpc.errors import ConfigValidationError

if TYPE_CHECKING:
    from raven.tui_rpc.dispatcher import Dispatcher


_MISSION_TASKS: dict[str, asyncio.Task[None]] = {}
_MISSION_RUN_LOCK = asyncio.Lock()
_TEMPLATE_RECIPES = {"gtm": "gtm.launch.v1"}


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


def _get_mission(service: GtmMissionService, mission_id: str) -> GtmMission:
    try:
        return service.get_mission(mission_id)
    except MissionNotFoundError as exc:
        raise ConfigValidationError("GTM mission was not found", data={"mission_id": mission_id}) from exc


async def gtm_plan_get(params: dict, *, service: GtmMissionService | None = None) -> dict:
    mission_id = _mission_id(params)
    mission = _get_mission(service or _service(), mission_id)
    return {"plan": mission.plan.model_dump(mode="json") if mission.plan is not None else None}


async def gtm_invocations_list(params: dict, *, service: GtmMissionService | None = None) -> dict:
    mission_id = _mission_id(params)
    mission = _get_mission(service or _service(), mission_id)
    return {"invocations": [row.model_dump(mode="json") for row in mission.skill_invocations]}


async def gtm_evidence_records(params: dict, *, service: GtmMissionService | None = None) -> dict:
    mission_id = _mission_id(params)
    mission = _get_mission(service or _service(), mission_id)
    return {"records": [row.model_dump(mode="json") for row in mission.evidence_records]}


async def gtm_plan_recompile(
    params: dict,
    *,
    service: GtmMissionService | None = None,
    resolver: SkillResolver | None = None,
) -> dict:
    mission_service = service or _service()
    mission_id = _mission_id(params)
    requested_objective = params.get("objective")
    requested_skills = params.get("skills") or None

    def compile_plan(mission: GtmMission, plan_version: int, budget: BudgetPolicy) -> MissionPlan:
        return MissionPlanner(resolver or default_resolver()).compile(
            mission_id=mission_id,
            objective=str(requested_objective or mission.objective),
            plan_version=plan_version,
            budget=budget,
            requested_skills=requested_skills,
        )

    try:
        mission = mission_service.recompile_plan(mission_id, compile_plan)
    except MissionNotFoundError as exc:
        raise ConfigValidationError("GTM mission was not found", data={"mission_id": mission_id}) from exc
    except MissionHasRunningWorkItemsError as exc:
        raise ConfigValidationError(
            "Mission cannot be recompiled while a work item is running",
            data={"mission_id": mission_id},
        ) from exc
    except PlanCompilationError as exc:
        raise ConfigValidationError(str(exc)) from exc
    return {"mission": mission.model_dump(mode="json")}


async def gtm_templates(params: dict) -> dict:
    del params
    offered = [template for template in list_templates() if template.id in _TEMPLATE_RECIPES]
    return {"templates": [template.model_dump(mode="json") for template in offered]}


async def gtm_evidence_list(params: dict, *, store: GtmEvidenceStore | None = None) -> dict:
    del params
    try:
        screenshots = (store or GtmEvidenceStore()).list()
    except EvidenceValidationError as exc:
        raise ConfigValidationError(str(exc)) from exc
    return {"screenshots": [screenshot.model_dump(mode="json") for screenshot in screenshots]}


async def gtm_evidence_get(params: dict, *, store: GtmEvidenceStore | None = None) -> dict:
    evidence_id = _required_text(params, "evidence_id")
    try:
        screenshot, content, content_type = (store or GtmEvidenceStore()).get(evidence_id)
    except EvidenceNotFoundError as exc:
        raise ConfigValidationError("GTM evidence screenshot was not found", data={"evidence_id": evidence_id}) from exc
    except EvidenceValidationError as exc:
        raise ConfigValidationError(str(exc), data={"evidence_id": evidence_id}) from exc
    return {
        "screenshot": screenshot.model_dump(mode="json"),
        "content_type": content_type,
        "data_base64": base64.b64encode(content).decode("ascii"),
    }


async def gtm_activity_list(
    params: dict,
    *,
    service: GtmMissionService | None = None,
    reader: GtmMissionActivityReader | None = None,
) -> dict:
    mission_id = _mission_id(params)
    mission_service = service or _service()
    try:
        mission = mission_service.get_mission(mission_id)
    except MissionNotFoundError as exc:
        raise ConfigValidationError(
            "GTM mission was not found",
            data={"mission_id": mission_id},
        ) from exc
    activity = (reader or GtmMissionActivityReader()).list(mission)
    return {"activity": [item.model_dump(mode="json") for item in activity]}


def _required_text(params: dict, name: str) -> str:
    value = params.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ConfigValidationError(f"{name} must be a non-empty string")
    return value.strip()


async def gtm_create(
    params: dict,
    *,
    service: GtmMissionService | None = None,
    resolver: SkillResolver | None = None,
) -> dict:
    title = _required_text(params, "title")
    objective = _required_text(params, "objective")
    template_id = _required_text(params, "template_id")
    try:
        template = get_template(template_id)
    except ValueError as exc:
        raise ConfigValidationError(str(exc)) from exc
    recipe_id = _TEMPLATE_RECIPES.get(template.id)
    if recipe_id is None:
        raise ConfigValidationError(f"template has no recipe: {template_id}")
    mission_service = service or _service()
    worker_timeout_seconds = params.get("worker_timeout_seconds", 180)
    if (
        isinstance(worker_timeout_seconds, bool)
        or not isinstance(worker_timeout_seconds, int)
        or not 10 <= worker_timeout_seconds <= 900
    ):
        raise ConfigValidationError("worker_timeout_seconds must be an integer between 10 and 900")
    max_tool_iterations = params.get("max_tool_iterations", 5)
    if (
        isinstance(max_tool_iterations, bool)
        or not isinstance(max_tool_iterations, int)
        or not 1 <= max_tool_iterations <= 20
    ):
        raise ConfigValidationError("max_tool_iterations must be an integer between 1 and 20")
    worker_max_output_tokens = params.get("worker_max_output_tokens", 2048)
    if (
        isinstance(worker_max_output_tokens, bool)
        or not isinstance(worker_max_output_tokens, int)
        or not 256 <= worker_max_output_tokens <= 4096
    ):
        raise ConfigValidationError("worker_max_output_tokens must be an integer between 256 and 4096")
    mission = mission_service.create_mission(
        title=title,
        objective=objective,
        brand=str(params.get("brand") or "Raven"),
        leader=HostIdentity(platform="raven", label="Raven"),
        metadata={
            "template_id": template.id,
            "template_name": template.name,
            "worker_timeout_seconds": worker_timeout_seconds,
            "max_tool_iterations": max_tool_iterations,
        },
    )
    try:
        plan = MissionPlanner(resolver or default_resolver()).compile(
            mission_id=mission.id,
            objective=objective,
            recipe_id=recipe_id,
            budget=BudgetPolicy(
                max_output_tokens=worker_max_output_tokens,
                max_tool_iterations=max_tool_iterations,
                max_wall_clock_seconds=worker_timeout_seconds,
            ),
            requested_skills=params.get("skills") or None,
        )
    except PlanCompilationError as exc:
        raise ConfigValidationError(str(exc)) from exc
    mission = mission_service.set_mission_plan(mission.id, plan)
    for item in plan_to_work_items(plan):
        mission = mission_service.add_work_item(mission.id, item)
    return {"mission": mission.model_dump(mode="json")}


async def _run_locked(runner: RavenMissionRunner, mission_id: str) -> None:
    async with _MISSION_RUN_LOCK:
        await runner.run(mission_id)


def _forget_mission_task(mission_id: str, completed_task: asyncio.Task[None]) -> None:
    if _MISSION_TASKS.get(mission_id) is completed_task:
        _MISSION_TASKS.pop(mission_id, None)


async def gtm_run(
    params: dict,
    *,
    service: GtmMissionService | None = None,
    agent_loop_factory: AgentLoopFactory | None = None,
) -> dict:
    mission_id = _mission_id(params)
    mission_service = service or _service()
    try:
        mission = mission_service.get_mission(mission_id)
    except MissionNotFoundError as exc:
        raise ConfigValidationError("Mission was not found", data={"mission_id": mission_id}) from exc
    active_task = _MISSION_TASKS.get(mission_id)
    if active_task is not None and not active_task.done():
        raise ConfigValidationError("Mission is already running", data={"mission_id": mission_id})
    # A mission with no work items has nothing completed, so the all() must be
    # guarded or a plan-less mission reads as finished before it ever ran.
    if mission.status == "completed" or (
        mission.work_items and all(worker.status == "completed" for worker in mission.work_items)
    ):
        raise ConfigValidationError("Mission has already completed", data={"mission_id": mission_id})
    if any(worker.status != "queued" for worker in mission.work_items):
        mission = mission_service.prepare_mission_retry(mission_id)
    if agent_loop_factory is None:
        raise ConfigValidationError("Raven AgentLoop is unavailable. Configure a model in Raven Web first.")
    agent_loop = agent_loop_factory()
    if agent_loop is None:
        raise ConfigValidationError("Raven AgentLoop is unavailable. Configure a model in Raven Web first.")
    task = asyncio.create_task(_run_locked(RavenMissionRunner(mission_service, agent_loop), mission_id))
    _MISSION_TASKS[mission_id] = task
    task.add_done_callback(lambda completed_task: _forget_mission_task(mission_id, completed_task))
    return {"mission": mission.model_dump(mode="json"), "started": True}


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


def register_gtm_methods(dispatcher: "Dispatcher", *, agent_loop_factory: AgentLoopFactory | None = None) -> None:
    async def run_mission(params: dict) -> dict:
        return await gtm_run(params, agent_loop_factory=agent_loop_factory)

    dispatcher.register("gtm.list", gtm_list)
    dispatcher.register("gtm.get", gtm_get)
    dispatcher.register("gtm.templates", gtm_templates)
    dispatcher.register("gtm.evidence.list", gtm_evidence_list)
    dispatcher.register("gtm.evidence.get", gtm_evidence_get)
    dispatcher.register("gtm.activity.list", gtm_activity_list)
    dispatcher.register("gtm.plan.get", gtm_plan_get)
    dispatcher.register("gtm.plan.recompile", gtm_plan_recompile)
    dispatcher.register("gtm.invocations.list", gtm_invocations_list)
    dispatcher.register("gtm.evidence.records", gtm_evidence_records)
    dispatcher.register("gtm.create", gtm_create)
    dispatcher.register("gtm.run", run_mission)
    dispatcher.register("gtm.demo.create", gtm_demo_create)
    dispatcher.register("gtm.demo.advance", gtm_demo_advance)


__all__ = [
    "gtm_activity_list",
    "gtm_demo_advance",
    "gtm_demo_create",
    "gtm_create",
    "gtm_evidence_get",
    "gtm_evidence_list",
    "gtm_evidence_records",
    "gtm_get",
    "gtm_invocations_list",
    "gtm_list",
    "gtm_plan_get",
    "gtm_plan_recompile",
    "gtm_run",
    "gtm_templates",
    "register_gtm_methods",
]
