from __future__ import annotations

from pathlib import Path

import pytest

from raven.gtm.mcp_server import create_mcp_server
from raven.gtm.models import HostIdentity
from raven.gtm.planner import MissionPlanner, plan_to_work_items
from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.runner import RavenMissionRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry
from tests.test_gtm_runner import _AgentLoop

_BUILTIN_SKILLS = Path(__file__).resolve().parents[2] / "raven" / "memory_engine" / "skills"
_FULL_LAUNCH = "Promote Raven with an executable 14-day content, SEO, PR, and outbound launch plan."
_POSITIONING_ONLY = "Refresh the Raven website positioning."
_FULL_LAUNCH_NODES = [
    "market_signals",
    "positioning",
    "strategy_review",
    "content",
    "campaign",
    "evaluation",
]
_POSITIONING_ONLY_NODES = ["market_signals", "positioning", "strategy_review", "evaluation"]
_FULL_LAUNCH_KINDS = [
    "market_signal_report",
    "positioning_brief",
    "strategy_review",
    "content_plan",
    "campaign_plan",
    "launch_evaluation",
]
_JUDGE_SKILL = "local/gtm-deliverable-judge"


def _resolver(tmp_path: Path) -> SkillResolver:
    # An explicit, per-test skill pool: never the developer's installed skills,
    # so the compiled plan is the same on every machine.
    return SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS),
        catalog=SKILL_CATALOG,
    )


def _fresh_service(store_path: Path) -> GtmMissionService:
    # A new service over a new store bound to the same file, so the only state
    # that crosses the call is what was durably persisted.
    return GtmMissionService(GtmMissionStore(store_path))


def _create_planned_mission(store_path: Path, tmp_path: Path, objective: str = _FULL_LAUNCH) -> str:
    service = _fresh_service(store_path)
    mission = service.create_mission(
        title="Promote Raven",
        objective=objective,
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    plan = MissionPlanner(_resolver(tmp_path)).compile(mission_id=mission.id, objective=objective)
    service.set_mission_plan(mission.id, plan)
    for item in plan_to_work_items(plan):
        service.add_work_item(mission.id, item)
    return mission.id


async def _run(store_path: Path, tmp_path: Path, mission_id: str, agent_loop: _AgentLoop) -> None:
    await RavenMissionRunner(
        _fresh_service(store_path),
        agent_loop,
        resolver=_resolver(tmp_path),
    ).run(mission_id)


class _FailsOnCampaign(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "campaign":
            raise RuntimeError("provider outage")
        await super().run_turn(req, emit, drain, **kwargs)


async def test_mission_survives_a_runtime_restart_and_resumes(tmp_path: Path) -> None:
    store_path = tmp_path / "missions.json"
    mission_id = _create_planned_mission(store_path, tmp_path)

    await _run(store_path, tmp_path, mission_id, _FailsOnCampaign())

    crashed = _fresh_service(store_path).get_mission(mission_id)
    assert crashed.status == "failed"
    assert [item.status for item in crashed.work_items] == [
        "completed",
        "completed",
        "completed",
        "completed",
        "failed",
        "queued",
    ]
    completed_before = [item.id for item in crashed.work_items if item.status == "completed"]
    artifacts_before = {artifact.id for artifact in crashed.artifacts}
    assert len(completed_before) == 4
    assert len(artifacts_before) == 4

    resumed_service = _fresh_service(store_path)
    resumed_service.prepare_mission_retry(mission_id)
    await RavenMissionRunner(resumed_service, _AgentLoop(), resolver=_resolver(tmp_path)).run(mission_id)

    done = _fresh_service(store_path).get_mission(mission_id)
    assert done.status == "completed"
    assert all(item.status == "completed" for item in done.work_items)
    assert set(completed_before) <= {item.id for item in done.work_items if item.status == "completed"}
    # The pre-crash deliverables survive as the same rows rather than being
    # re-produced, which is what makes the resume a resume.
    assert artifacts_before <= {artifact.id for artifact in done.artifacts}
    assert [artifact.kind for artifact in done.artifacts] == _FULL_LAUNCH_KINDS
    assert done.plan is not None
    assert done.plan.plan_version == 1
    assert [node.id for node in done.plan.nodes] == _FULL_LAUNCH_NODES
    assert [item.attempt for item in done.work_items] == [0, 0, 0, 0, 1, 1]


async def test_every_artifact_traces_to_skill_model_and_evidence(tmp_path: Path) -> None:
    store_path = tmp_path / "missions.json"
    mission_id = _create_planned_mission(store_path, tmp_path)

    await _run(store_path, tmp_path, mission_id, _AgentLoop())

    mission = _fresh_service(store_path).get_mission(mission_id)
    invocations = {row.id: row for row in mission.skill_invocations}
    work_item_ids = {item.id for item in mission.work_items}
    assert len(invocations) == len(_FULL_LAUNCH_NODES)
    assert [artifact.kind for artifact in mission.artifacts] == _FULL_LAUNCH_KINDS

    for artifact in mission.artifacts:
        assert artifact.producer_invocation_id
        row = invocations[artifact.producer_invocation_id]
        assert row.skill_id.startswith("local/gtm-")
        assert row.skill_version == "1.0.0"
        assert row.content_digest.startswith("sha256:")
        assert row.model == "test-model"
        assert row.provider == "openrouter"
        assert row.outcome == "success"
        assert row.work_item_id in work_item_ids
        # Both directions have to hold: the artifact names the invocation that
        # produced it, and that invocation names the artifact back.
        assert row.output_artifact_ids == [artifact.id]
        assert artifact.evidence

    assert {row.skill_id for row in mission.skill_invocations} == {
        "local/gtm-market-signals",
        "local/gtm-positioning",
        "local/gtm-strategy-review",
        "local/gtm-content-plan",
        "local/gtm-campaign-plan",
        _JUDGE_SKILL,
    }
    evaluation_artifact = next(item for item in mission.artifacts if item.kind == "launch_evaluation")
    assert invocations[evaluation_artifact.producer_invocation_id].skill_id == _JUDGE_SKILL


async def test_mission_state_outlives_the_host_and_is_readable_over_mcp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_path = tmp_path / "missions.json"
    mission_id = _create_planned_mission(store_path, tmp_path)
    await _run(store_path, tmp_path, mission_id, _AgentLoop())

    # The producing runtime is gone. A fresh MCP host is handed no service and
    # has to find the same mission through the configured store alone.
    monkeypatch.setenv("RAVEN_GTM_STORE", str(store_path))
    server = create_mcp_server(resolver=_resolver(tmp_path))

    names = {tool.name for tool in await server.list_tools()}
    assert {"raven_mission_status", "raven_artifact_list"} <= names

    _, status = await server.call_tool("raven_mission_status", {"mission_id": mission_id})
    _, artifacts = await server.call_tool("raven_artifact_list", {"mission_id": mission_id})
    _, missions = await server.call_tool("raven_gtm_list_missions", {})

    assert status["id"] == mission_id
    assert status["status"] == "completed"
    assert status["plan_version"] == 1
    assert [item["role"] for item in status["work_items"]] == _FULL_LAUNCH_NODES
    assert [item["status"] for item in status["work_items"]] == ["completed"] * len(_FULL_LAUNCH_NODES)
    assert status["artifact_kinds"] == _FULL_LAUNCH_KINDS
    assert status["invocation_count"] == len(_FULL_LAUNCH_NODES)
    assert status["latest_verdict"] == "pass"
    assert status["usage"]["input_tokens"] == 600
    assert status["usage"]["output_tokens"] == 240
    assert status["usage"]["cost_usd"] == pytest.approx(0.06)

    listed = artifacts["result"]
    assert [item["kind"] for item in listed] == _FULL_LAUNCH_KINDS
    assert all(item["producer_invocation_id"] for item in listed)
    assert all(item["evidence"] for item in listed)
    assert [mission["id"] for mission in missions["result"]] == [mission_id]


async def test_evaluation_reports_a_verdict_rather_than_completion(tmp_path: Path) -> None:
    store_path = tmp_path / "missions.json"
    mission_id = _create_planned_mission(store_path, tmp_path)

    await _run(store_path, tmp_path, mission_id, _AgentLoop())

    mission = _fresh_service(store_path).get_mission(mission_id)
    assert len(mission.evaluations) == 1
    latest = mission.evaluations[-1]
    assert latest.verdict == "pass"
    assert latest.objective_coverage == 1.0
    assert latest.missing_requirements == []
    assert latest.evaluator == _JUDGE_SKILL
    evaluation_item = next(item for item in mission.work_items if item.plan_node_id == "evaluation")
    assert evaluation_item.summary == "Verdict: pass."


async def test_two_objectives_execute_different_node_counts(tmp_path: Path) -> None:
    store_path = tmp_path / "missions.json"
    executed: dict[str, list[str | None]] = {}
    for objective in (_POSITIONING_ONLY, _FULL_LAUNCH):
        mission_id = _create_planned_mission(store_path, tmp_path, objective)
        await _run(store_path, tmp_path, mission_id, _AgentLoop())
        mission = _fresh_service(store_path).get_mission(mission_id)
        assert mission.status == "completed"
        assert len(mission.skill_invocations) == len(mission.work_items)
        executed[objective] = [item.plan_node_id for item in mission.work_items]

    assert executed[_POSITIONING_ONLY] == _POSITIONING_ONLY_NODES
    assert executed[_FULL_LAUNCH] == _FULL_LAUNCH_NODES
    assert len(executed[_POSITIONING_ONLY]) < len(executed[_FULL_LAUNCH])
