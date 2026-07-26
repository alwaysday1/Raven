from __future__ import annotations

import asyncio
from pathlib import Path

from raven.gtm.contracts import REQUIRED_SECTIONS, get_contract
from raven.gtm.models import HostIdentity
from raven.gtm.planner import MissionPlanner, plan_to_work_items
from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.runner import RavenMissionRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry
from tests.test_gtm_runner import _AgentLoop

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")
_FULL_LAUNCH = "Promote Raven with an executable 14-day content, SEO, PR, and outbound launch plan."


def _resolver(tmp_path: Path) -> SkillResolver:
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    return SkillResolver(registry, catalog=SKILL_CATALOG)


def _planned_mission(tmp_path: Path, objective: str = _FULL_LAUNCH):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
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
    return service, service.get_mission(mission.id)


def test_run_records_one_invocation_per_node(tmp_path: Path) -> None:
    service, mission = _planned_mission(tmp_path)
    runner = RavenMissionRunner(service, _AgentLoop(), resolver=_resolver(tmp_path))
    asyncio.run(runner.run(mission.id))
    done = service.get_mission(mission.id)
    assert done.status == "completed"
    assert len(done.skill_invocations) == len(done.plan.nodes)
    assert {row.outcome for row in done.skill_invocations} == {"success"}


def test_every_artifact_traces_to_an_invocation_and_a_skill(tmp_path: Path) -> None:
    service, mission = _planned_mission(tmp_path)
    asyncio.run(RavenMissionRunner(service, _AgentLoop(), resolver=_resolver(tmp_path)).run(mission.id))
    done = service.get_mission(mission.id)
    by_id = {row.id: row for row in done.skill_invocations}
    assert done.artifacts
    for artifact in done.artifacts:
        invocation = by_id[artifact.producer_invocation_id]
        assert invocation.skill_id.startswith("local/gtm-")
        assert invocation.content_digest.startswith("sha256:")
        assert artifact.id in invocation.output_artifact_ids


def test_capsule_carries_the_resolved_skill_body(tmp_path: Path) -> None:
    service, mission = _planned_mission(tmp_path)
    loop = _AgentLoop()
    captured: list[str] = []

    original = loop.run_turn

    async def recording(req, emit, drain, **kwargs):
        captured.append(req.text)
        return await original(req, emit, drain, **kwargs)

    loop.run_turn = recording
    asyncio.run(RavenMissionRunner(service, loop, resolver=_resolver(tmp_path)).run(mission.id))
    assert any("# GTM market signals" in text for text in captured)
    assert any("Prefer primary sources over summaries." in text for text in captured)


def test_capsule_carries_the_contract_sections_and_rubric(tmp_path: Path) -> None:
    service, mission = _planned_mission(tmp_path)
    loop = _AgentLoop()
    captured: list[str] = []

    original = loop.run_turn

    async def recording(req, emit, drain, **kwargs):
        captured.append(req.text)
        return await original(req, emit, drain, **kwargs)

    loop.run_turn = recording
    asyncio.run(RavenMissionRunner(service, loop, resolver=_resolver(tmp_path)).run(mission.id))
    assert captured
    assert all(", ".join(REQUIRED_SECTIONS) in text for text in captured)
    rubric = get_contract("market_signal_report").acceptance_rubric[0]
    assert any(rubric in text for text in captured)


def test_runner_holds_no_artifact_kind_prompt_rules() -> None:
    source = Path("raven/gtm/runner.py").read_text(encoding="utf-8")
    for leaked in ("campaign_plan", "14-row", "Verdict: pass", "experiment_report"):
        assert leaked not in source, f"runner still hard-codes {leaked}"


def test_smaller_objective_runs_fewer_nodes(tmp_path: Path) -> None:
    service, mission = _planned_mission(tmp_path, "Refresh the Raven website positioning.")
    asyncio.run(RavenMissionRunner(service, _AgentLoop(), resolver=_resolver(tmp_path)).run(mission.id))
    done = service.get_mission(mission.id)
    assert len(done.work_items) == 4
    assert len(done.skill_invocations) == 4


def test_failed_node_marks_invocation_failed(tmp_path: Path) -> None:
    class _EmptyLoop(_AgentLoop):
        async def run_turn(self, req, emit, drain, **kwargs):
            kwargs["text_sink"]["text"] = ""

    service, mission = _planned_mission(tmp_path)
    asyncio.run(RavenMissionRunner(service, _EmptyLoop(), resolver=_resolver(tmp_path)).run(mission.id))
    done = service.get_mission(mission.id)
    assert done.status == "failed"
    assert done.skill_invocations[0].outcome == "failed"
    assert done.work_items[0].status == "failed"


def test_missing_plan_fails_the_mission_without_running_a_node(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    mission = service.create_mission(
        title="Promote Raven",
        objective=_FULL_LAUNCH,
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    asyncio.run(RavenMissionRunner(service, _AgentLoop(), resolver=_resolver(tmp_path)).run(mission.id))
    done = service.get_mission(mission.id)
    assert done.status == "failed"
    assert done.skill_invocations == []
    assert done.artifacts == []
