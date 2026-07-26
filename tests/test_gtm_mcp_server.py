from __future__ import annotations

import re
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from raven.cli.gtm_commands import gtm_app
from raven.gtm.mcp_server import create_mcp_server
from raven.gtm.models import Artifact, BudgetPolicy, HostIdentity, MissionPlan
from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")


def _resolver(tmp_path: Path) -> SkillResolver:
    return SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS),
        catalog=SKILL_CATALOG,
    )


@pytest.mark.asyncio
async def test_mcp_server_exposes_host_led_mission_tools(tmp_path: Path):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    tools = await server.list_tools()
    names = {tool.name for tool in tools}
    descriptions = {tool.name: tool.description for tool in tools}

    assert "raven_gtm_list_missions" in names
    assert "raven_gtm_create_mission" in names
    assert "raven_gtm_add_work_item" in names
    assert "raven_gtm_start_work_item" in names
    assert "raven_gtm_record_artifact" in names
    assert "raven_gtm_set_evolution_status" in names
    assert "raven_gtm_handoff" in names
    assert "raven_gtm_create_sample_mission" in names
    assert "raven_gtm_advance_sample_mission" in names
    assert all(descriptions[name] for name in names)


@pytest.mark.asyncio
async def test_mcp_server_exposes_high_level_mission_tools(tmp_path: Path):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    names = {tool.name for tool in await server.list_tools()}
    assert {
        "raven_mission_create",
        "raven_mission_compile",
        "raven_mission_start",
        "raven_mission_status",
        "raven_artifact_list",
        "raven_artifact_get",
    } <= names
    assert "raven_gtm_list_missions" in names


@pytest.mark.asyncio
async def test_raven_mission_create_and_compile_share_the_service_layer(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service, resolver=_resolver(tmp_path))

    _, created = await server.call_tool(
        "raven_mission_create", {"objective": "Refresh positioning.", "title": "Promote Raven"}
    )
    mission_id = created["id"]
    assert created["leader"]["platform"] == "codex"

    _, compiled = await server.call_tool("raven_mission_compile", {"mission_id": mission_id})

    assert compiled["plan"]["plan_version"] == 1
    assert len(compiled["work_items"]) == 4

    mission = service.get_mission(mission_id)
    assert mission.plan is not None
    assert len(mission.work_items) == 4


@pytest.mark.asyncio
async def test_raven_mission_status_reports_plan_version_and_usage(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service, resolver=_resolver(tmp_path))

    _, created = await server.call_tool("raven_mission_create", {"objective": "Refresh positioning."})
    mission_id = created["id"]
    await server.call_tool("raven_mission_compile", {"mission_id": mission_id})

    _, status = await server.call_tool("raven_mission_status", {"mission_id": mission_id})

    assert status["id"] == mission_id
    assert status["plan_version"] == 1
    assert status["invocation_count"] == 0
    assert status["latest_verdict"] is None
    assert status["usage"] == {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}


@pytest.mark.asyncio
async def test_raven_artifact_list_and_get_return_the_real_artifact_id(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Refresh positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    mission = service.add_artifact(
        mission.id,
        Artifact(kind="positioning_brief", title="Brief", summary="Summary", content="Body"),
    )
    artifact = mission.artifacts[0]

    _, listed = await server.call_tool("raven_artifact_list", {"mission_id": mission.id})
    assert listed["result"][0]["id"] == artifact.id
    assert listed["result"][0]["kind"] == "positioning_brief"

    _, fetched = await server.call_tool("raven_artifact_get", {"mission_id": mission.id, "artifact_id": artifact.id})
    assert fetched["id"] == artifact.id
    assert fetched["content"] == "Body"

    with pytest.raises(ToolError):
        await server.call_tool("raven_artifact_get", {"mission_id": mission.id, "artifact_id": "missing"})


@pytest.mark.asyncio
async def test_raven_mission_compile_refuses_while_a_work_item_is_running(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service, resolver=_resolver(tmp_path))
    _, created = await server.call_tool("raven_mission_create", {"objective": "Refresh positioning."})
    mission_id = created["id"]
    _, compiled = await server.call_tool("raven_mission_compile", {"mission_id": mission_id})
    item_id = compiled["work_items"][0]["id"]
    service.update_work_item(mission_id, item_id, status="running")

    with pytest.raises(ToolError, match="running"):
        await server.call_tool("raven_mission_compile", {"mission_id": mission_id})


@pytest.mark.asyncio
async def test_raven_mission_compile_preserves_a_non_default_budget(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service, resolver=_resolver(tmp_path))
    mission = service.create_mission(
        title="Promote Raven",
        objective="Refresh positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    budget = BudgetPolicy(max_cost_usd=42.0, max_output_tokens=3000, max_tool_iterations=12, max_wall_clock_seconds=600)
    service.set_mission_plan(
        mission.id,
        MissionPlan(
            mission_id=mission.id,
            plan_version=1,
            recipe_id="gtm.launch.v1",
            objective_summary=mission.objective,
            budget=budget,
        ),
    )

    _, compiled = await server.call_tool("raven_mission_compile", {"mission_id": mission.id})

    assert compiled["plan"]["plan_version"] == 2
    assert compiled["plan"]["budget"]["max_cost_usd"] == 42.0
    assert compiled["plan"]["budget"]["max_output_tokens"] == 3000
    assert compiled["plan"]["budget"]["max_tool_iterations"] == 12
    assert compiled["plan"]["budget"]["max_wall_clock_seconds"] == 600


@pytest.mark.asyncio
async def test_raven_mission_compile_raises_a_clear_error_for_a_missing_mission(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service, resolver=_resolver(tmp_path))

    with pytest.raises(ToolError) as exc_info:
        await server.call_tool("raven_mission_compile", {"mission_id": "missing"})

    message = str(exc_info.value)
    assert "missing" in message
    assert "not found" in message


@pytest.mark.asyncio
async def test_raven_mission_status_raises_a_clear_error_for_a_missing_mission(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    with pytest.raises(ToolError) as exc_info:
        await server.call_tool("raven_mission_status", {"mission_id": "missing"})

    message = str(exc_info.value)
    assert "missing" in message
    assert "not found" in message


@pytest.mark.asyncio
async def test_raven_artifact_list_raises_a_clear_error_for_a_missing_mission(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    with pytest.raises(ToolError) as exc_info:
        await server.call_tool("raven_artifact_list", {"mission_id": "missing"})

    message = str(exc_info.value)
    assert "missing" in message
    assert "not found" in message


@pytest.mark.asyncio
async def test_raven_artifact_get_raises_a_clear_error_for_a_missing_mission(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    with pytest.raises(ToolError) as exc_info:
        await server.call_tool("raven_artifact_get", {"mission_id": "missing", "artifact_id": "whatever"})

    message = str(exc_info.value)
    assert "missing" in message
    assert "not found" in message


@pytest.mark.asyncio
async def test_raven_gtm_get_mission_raises_a_clear_error_for_a_missing_mission(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)

    with pytest.raises(ToolError) as exc_info:
        await server.call_tool("raven_gtm_get_mission", {"mission_id": "missing"})

    message = str(exc_info.value)
    assert "missing" in message
    assert "not found" in message


@pytest.mark.asyncio
async def test_raven_mission_start_and_evaluation_run_name_a_registered_cli_command(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    server = create_mcp_server(service)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Refresh positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )
    registered = {command.name or command.callback.__name__ for command in gtm_app.registered_commands}

    for tool in ("raven_mission_start", "raven_evaluation_run"):
        with pytest.raises(ToolError) as exc_info:
            await server.call_tool(tool, {"mission_id": mission.id})

        message = str(exc_info.value)
        assert f"raven gtm run {mission.id}" in message
        named = set(re.findall(r"raven gtm ([a-z][a-z-]*)", message))
        assert named, f"{tool} names no raven gtm command: {message}"
        assert named <= registered, f"{tool} points at a CLI command that does not exist: {named - registered}"
