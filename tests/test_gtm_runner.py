from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from raven.agent.tools.base import Tool
from raven.agent.tools.registry import ToolRegistry
from raven.gtm.contracts import contract_for_artifact_kind, get_contract, validate_artifact
from raven.gtm.models import BudgetPolicy, HostIdentity
from raven.gtm.planner import MissionPlanner, plan_to_work_items
from raven.gtm.recipes import SKILL_CATALOG, get_recipe
from raven.gtm.runner import RavenMissionRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry
from raven.spine.events import ToolEvent, ToolPhase
from raven.tui_rpc.errors import ConfigValidationError
from raven.tui_rpc.methods.gtm import gtm_create

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")
_FULL_LAUNCH = "Promote Raven with an executable 14-day content, SEO, PR, and outbound launch plan."
_SIGNAL_URL = "https://example.test/signal"


def _resolver(tmp_path: Path) -> SkillResolver:
    return SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS),
        catalog=SKILL_CATALOG,
    )


def _resolver_missing_judge_skill(tmp_path: Path) -> SkillResolver:
    # A real, on-disk skill pool that genuinely lacks gtm-deliverable-judge,
    # so resolution fails through the real SkillResolver rather than a
    # patched internal. Every other builtin skill stays installed, so the
    # producing nodes still resolve and run normally.
    stripped_skills = tmp_path / "skills_without_judge"
    shutil.copytree(_BUILTIN_SKILLS, stripped_skills)
    shutil.rmtree(stripped_skills / "gtm-deliverable-judge")
    registry = SkillRegistry(workspace=tmp_path / "workspace_without_judge", builtin_skills_dir=stripped_skills)
    return SkillResolver(registry, catalog=SKILL_CATALOG)


def _planned(
    tmp_path: Path,
    objective: str = _FULL_LAUNCH,
    budget: BudgetPolicy | None = None,
) -> tuple[GtmMissionService, str]:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    mission = service.create_mission(
        title="Promote Raven",
        objective=objective,
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    plan = MissionPlanner(_resolver(tmp_path)).compile(
        mission_id=mission.id,
        objective=objective,
        budget=budget,
    )
    service.set_mission_plan(mission.id, plan)
    for item in plan_to_work_items(plan):
        service.add_work_item(mission.id, item)
    return service, mission.id


class _Provider:
    provider_name = "openrouter"


class _AgentLoop:
    model = "test-model"
    provider = _Provider()
    iteration_budgets: list[int] = []
    tool_modes: list[bool] = []
    output_budgets: list[int] = []
    stream_modes: list[bool] = []
    conversations: list[str] = []
    reasoning_efforts: list[str | None] = []
    injected_tools: list[tuple[str, list[str]]] = []

    async def run_turn(
        self,
        req,
        emit,
        drain,
        *,
        stream,
        usage_sink=None,
        text_sink=None,
        max_iterations=None,
        tools_enabled=True,
        max_output_tokens=None,
        reasoning_effort=None,
        extra_tools=None,
    ):
        del emit, drain
        assert isinstance(req.text, str)
        assert req.text
        self.iteration_budgets.append(max_iterations)
        self.tool_modes.append(tools_enabled)
        self.output_budgets.append(max_output_tokens)
        self.stream_modes.append(stream)
        self.conversations.append(req.conversation)
        self.reasoning_efforts.append(reasoning_effort)
        self.injected_tools.append((req.source.sender_id, [tool.name for tool in extra_tools or []]))
        if usage_sink is not None:
            usage_sink.update({"prompt_tokens": 100, "completion_tokens": 40, "cost_usd": 0.01})
        if text_sink is not None:
            campaign_rows = "\n".join(
                f"| Day {day} | Owner | Channel | Deliverable | CTA | Metric |" for day in range(1, 15)
            )
            recommended_actions = (
                "Launch the measured experiment."
                if req.source.sender_id != "campaign"
                else (
                    "| Day | Owner | Channel | Deliverable | CTA | Success metric |\n"
                    "| --- | --- | --- | --- | --- | --- |\n"
                    f"{campaign_rows}\n"
                    "PR/KOL and B2B outreach, SEO/GEO, and CRO experiments."
                )
            )
            text_sink["text"] = (
                f"# {req.source.sender_id}\n\n"
                "## Findings\nEvidence-backed result. Evaluation verdict: pass.\n\n"
                "## Evidence and assumptions\nSource: https://example.test/evidence\n\n"
                f"## Recommended actions\n{recommended_actions}\n\n"
                "## Risks and uncertainty\nAssumption: the audience signal remains stable.\n\n"
                "## Next steps\nReview the result after one week."
            )


class _RepairingAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "campaign" and not req.conversation.endswith(":repair"):
            kwargs["text_sink"]["text"] = "## Findings\nIncomplete draft."
            kwargs["usage_sink"].update({"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.001})
            self.conversations.append(req.conversation)
            return
        await super().run_turn(req, emit, drain, **kwargs)


class _FailingReviewAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        await super().run_turn(req, emit, drain, **kwargs)
        if req.source.sender_id == "evaluation":
            kwargs["text_sink"]["text"] = kwargs["text_sink"]["text"].replace(
                "Evidence-backed result. Evaluation verdict: pass.",
                "Verdict: fail. The Mission objective is not fully delivered.",
            )


class _StallingAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain, kwargs
        await asyncio.sleep(30)


class _BillingThenStallingAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain
        kwargs["usage_sink"].update({"prompt_tokens": 256, "completion_tokens": 4096, "cost_usd": 0.12})
        await asyncio.sleep(30)


class _BillingUnrepairableAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain
        kwargs["usage_sink"].update({"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.001})
        kwargs["text_sink"]["text"] = "## Findings\nIncomplete draft."


class _ExplodingJudgeAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "evaluation":
            raise RuntimeError("judge turn exploded")
        await super().run_turn(req, emit, drain, **kwargs)


class _ToolCallingAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "market_signals":
            await emit(ToolEvent(phase=ToolPhase.START, tool_call_id="call-1", name="web_fetch"))
            await emit(ToolEvent(phase=ToolPhase.COMPLETE, tool_call_id="call-1", result_preview="HTTP 200"))
            await emit(ToolEvent(phase=ToolPhase.START, tool_call_id="call-2", name="web_fetch"))
        await super().run_turn(req, emit, drain, **kwargs)


class _FakeWebSearch(Tool):
    name = "web_search"
    description = "fake search"
    parameters = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    async def execute(self, **kwargs) -> str:
        return f"Raven launch coverage\n{_SIGNAL_URL} Raven ships durable GTM missions with recorded evidence.\n"


class _FakeWebFetch(Tool):
    name = "web_fetch"
    description = "fake fetch"
    parameters = {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}

    async def execute(self, **kwargs) -> str:
        return "unused"


class _SignalSearchingAgentLoop(_AgentLoop):
    """Runs whatever tools the turn was lent, the way the real registry would."""

    def __init__(self) -> None:
        self.tools = ToolRegistry()
        self.tools.register(_FakeWebSearch())
        self.tools.register(_FakeWebFetch())
        self.judge_capsule = ""

    async def run_turn(self, req, emit, drain, **kwargs):
        for index, tool in enumerate(kwargs.get("extra_tools") or [], start=1):
            call_id = f"call-{index}"
            await emit(ToolEvent(phase=ToolPhase.START, tool_call_id=call_id, name=tool.name))
            # Mirror AgentLoop._turn_scoped_tools: a lent tool answers a call only
            # from the turn that borrowed it, so the fake has to lend it too.
            token = tool.authorize_turn()
            try:
                result = await tool.execute(query="raven launch signals")
            finally:
                tool.reset_turn_authorization(token)
            await emit(ToolEvent(phase=ToolPhase.COMPLETE, tool_call_id=call_id, result_preview=result[:80]))
        if req.source.sender_id == "evaluation":
            self.judge_capsule = req.text
        await super().run_turn(req, emit, drain, **kwargs)


class _FlakyPositioningAgentLoop(_AgentLoop):
    def __init__(self) -> None:
        self.failed_once = False

    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "positioning" and not self.failed_once:
            self.failed_once = True
            kwargs["text_sink"]["text"] = ""
            return
        await super().run_turn(req, emit, drain, **kwargs)


class _BillingFlakyPositioningAgentLoop(_AgentLoop):
    """Burns tokens on the positioning turn that fails, then delivers on the retry."""

    def __init__(self) -> None:
        self.failed_once = False

    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "positioning" and not self.failed_once:
            self.failed_once = True
            kwargs["usage_sink"].update({"prompt_tokens": 700, "completion_tokens": 300, "cost_usd": 0.05})
            kwargs["text_sink"]["text"] = ""
            return
        await super().run_turn(req, emit, drain, **kwargs)


def _ledger_totals(mission) -> tuple[int, int, float]:
    rows = [row.token_usage for row in mission.skill_invocations]
    return (
        sum(row.input_tokens for row in rows),
        sum(row.output_tokens for row in rows),
        sum(row.cost_usd for row in rows),
    )


def _fresh(agent_loop: _AgentLoop) -> _AgentLoop:
    agent_loop.iteration_budgets = []
    agent_loop.tool_modes = []
    agent_loop.output_budgets = []
    agent_loop.stream_modes = []
    agent_loop.conversations = []
    agent_loop.reasoning_efforts = []
    agent_loop.injected_tools = []
    return agent_loop


async def test_standalone_runner_delivers_artifacts_and_proposes_candidate(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "completed"
    assert mission.leader.platform == "raven"
    assert len(mission.work_items) == 6
    assert all(item.status == "completed" for item in mission.work_items)
    assert all(item.model == "test-model" for item in mission.work_items)
    assert all(item.provider == "openrouter" for item in mission.work_items)
    assert len(mission.artifacts) == 6
    assert mission.usage.input_tokens == 600
    assert mission.evaluations[-1].verdict == "pass"
    assert mission.evaluations[-1].evaluator == "local/gtm-deliverable-judge"
    assert mission.evolutions[-1].status == "proposed"
    assert mission.capabilities == {}
    produced = [artifact for artifact in mission.artifacts if artifact.kind != "launch_evaluation"]
    assert all("https://example.test/evidence" in artifact.evidence for artifact in produced)
    assert all(artifact.evidence for artifact in mission.artifacts)
    assert agent_loop.iteration_budgets == [5, 1, 1, 1, 1, 1]
    assert agent_loop.tool_modes == [True, False, False, False, False, False]
    assert agent_loop.output_budgets == [2048, 2048, 3072, 2048, 4096, 3072]
    assert agent_loop.stream_modes == [True, True, True, True, True, True]
    assert agent_loop.reasoning_efforts == [None, "none", "none", "none", "none", "none"]
    assert all(":invocation:" in conversation for conversation in agent_loop.conversations)


async def test_tools_are_enabled_only_for_read_policy_nodes(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    plan = service.get_mission(mission_id).plan
    assert plan is not None
    assert agent_loop.tool_modes == [node.tool_policy == "read" for node in plan.nodes]
    assert [node.model_profile for node in plan.nodes][0] == "fast"


def _expected_output_budget(base: int, kind: str) -> int:
    floor = get_contract(kind).max_output_tokens
    return max(base, floor) if floor is not None else base


async def test_output_token_floor_boosts_campaign_and_judge_nodes(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    plan = service.get_mission(mission_id).plan
    assert plan is not None
    kinds = [node.output_contract_kind for node in plan.nodes]
    assert "campaign_plan" in kinds
    assert "launch_evaluation" in kinds
    base = plan.budget.max_output_tokens
    expected = [_expected_output_budget(base, kind) for kind in kinds]
    assert agent_loop.output_budgets == expected
    # The judge slot must follow exactly the same floor rule as every producing node.
    judge_index = kinds.index("launch_evaluation")
    assert agent_loop.output_budgets[judge_index] == _expected_output_budget(base, "launch_evaluation")


async def test_output_token_floor_tracks_a_budget_above_every_contract_floor(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path, budget=BudgetPolicy(max_output_tokens=8192))

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    plan = service.get_mission(mission_id).plan
    assert plan is not None
    kinds = [node.output_contract_kind for node in plan.nodes]
    judge_index = kinds.index("launch_evaluation")
    # A budget above every contract floor must flow straight through for every
    # node, including the judge - proving the two formulas cannot diverge.
    assert agent_loop.output_budgets[judge_index] == 8192
    assert all(budget == 8192 for budget in agent_loop.output_budgets)


async def test_runner_repairs_incomplete_artifact_before_recording(tmp_path: Path) -> None:
    agent_loop = _fresh(_RepairingAgentLoop())
    service, mission_id = _planned(tmp_path, budget=BudgetPolicy(max_output_tokens=4096))

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    campaign = next(artifact for artifact in mission.artifacts if artifact.kind == "campaign_plan")
    invocation = next(row for row in mission.skill_invocations if row.id == campaign.producer_invocation_id)
    assert mission.status == "completed"
    assert validate_artifact(contract_for_artifact_kind(campaign.kind), campaign.content).ok
    assert any(
        conversation.endswith(f":invocation:{invocation.id}:repair") for conversation in agent_loop.conversations
    )
    assert agent_loop.output_budgets[4] == 3072
    assert agent_loop.reasoning_efforts[4] == "none"


def _invocation_for(mission, node_id: str):
    item = next(entry for entry in mission.work_items if (entry.plan_node_id or entry.role) == node_id)
    return next(row for row in mission.skill_invocations if row.work_item_id == item.id)


async def test_invocation_records_only_the_tools_the_turn_actually_called(tmp_path: Path) -> None:
    agent_loop = _fresh(_ToolCallingAgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    signals = _invocation_for(mission, "market_signals")
    # This node declares market_signal_search and the turn called only web_fetch,
    # so a declared-tools copy would put an uncalled name on the provenance row.
    assert "market_signal_search" in SKILL_CATALOG["local/gtm-market-signals"].required_tools
    assert signals.tool_names == ["web_fetch"]
    assert signals.declared_tool_names == ["market_signal_search", "web_fetch"]
    assert all(row.tool_names == [] for row in mission.skill_invocations if row.id != signals.id)


async def test_invocation_tool_names_stay_empty_when_no_tool_runs(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    signals = _invocation_for(mission, "market_signals")
    assert agent_loop.tool_modes[0] is True
    assert signals.tool_names == []
    assert signals.declared_tool_names == ["market_signal_search", "web_fetch"]
    assert all(row.tool_names == [] for row in mission.skill_invocations)


async def test_signal_tool_is_lent_only_to_read_policy_nodes(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    plan = service.get_mission(mission_id).plan
    assert plan is not None
    # The judge trails the producing nodes and must stay tool-free, so its turn
    # is lent nothing at all.
    assert agent_loop.injected_tools == [
        (node.id, ["market_signal_search"] if node.tool_policy == "read" else []) for node in plan.nodes
    ]
    assert ("market_signals", ["market_signal_search"]) in agent_loop.injected_tools
    assert ("evaluation", []) in agent_loop.injected_tools


async def test_signal_tool_wraps_the_web_tools_the_loop_already_has(tmp_path: Path) -> None:
    agent_loop = _fresh(_SignalSearchingAgentLoop())
    service, mission_id = _planned(tmp_path)
    runner = RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path))
    plan = service.get_mission(mission_id).plan
    assert plan is not None
    read_node = next(node for node in plan.nodes if node.tool_policy == "read")
    quiet_node = next(node for node in plan.nodes if node.tool_policy != "read")

    tools = runner._signal_tools(mission_id, read_node)

    assert [tool.name for tool in tools] == ["market_signal_search"]
    # Reusing the loop's own web tools is what gives the mission search the host's
    # configured API keys and proxy instead of an unconfigured pair.
    assert tools[0].search_tool is agent_loop.tools.get("web_search")
    assert tools[0].fetch_tool is agent_loop.tools.get("web_fetch")
    # The name the runtime registers has to be the name the catalog declares.
    assert tools[0].name in SKILL_CATALOG["local/gtm-market-signals"].required_tools
    assert runner._signal_tools(mission_id, quiet_node) == []


async def test_market_signals_node_records_evidence_the_judge_reads(tmp_path: Path) -> None:
    agent_loop = _fresh(_SignalSearchingAgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert len(mission.evidence_records) == 1
    record = mission.evidence_records[0]
    assert record.source_url == _SIGNAL_URL
    assert record.retrieved_with == "market_signal_search"
    assert "Raven ships durable GTM missions" in record.excerpt
    # Executed, not declared: the name lands on the row because the turn called it.
    assert _invocation_for(mission, "market_signals").tool_names == ["market_signal_search"]
    evaluation = mission.evaluations[-1]
    assert f"{record.id} {record.source_url}" in agent_loop.judge_capsule
    assert "No evidence was recorded." not in agent_loop.judge_capsule
    assert evaluation.evidence_quality == 1.0
    assert evaluation.metrics["evidence_count"] == 1.0
    assert any(event.type == "evidence.recorded" for event in mission.events)


async def test_evolution_proposal_names_the_capability_not_the_recipe_id(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.plan is not None
    proposal = mission.evolutions[-1]
    assert mission.plan.recipe_id == "gtm.launch.v1"
    assert proposal.capability == get_recipe(mission.plan.recipe_id).capability == "gtm.launch"

    service.set_evolution_status(mission_id, proposal.id, status="validated")
    service.set_evolution_status(mission_id, proposal.id, status="canary")
    promoted = service.set_evolution_status(mission_id, proposal.id, status="promoted")
    # Keyed on the capability, a later recipe version continues this history
    # instead of restarting promotion at v1 under its own id.
    assert promoted.capabilities == {"gtm.launch": "v2"}


async def test_runner_does_not_propose_evolution_after_failed_review(tmp_path: Path) -> None:
    agent_loop = _fresh(_FailingReviewAgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "completed"
    assert mission.evaluations[-1].verdict == "fail"
    assert mission.evaluations[-1].objective_coverage == 1.0
    assert mission.evaluations[-1].missing_requirements == []
    assert mission.evolutions == []
    assert mission.capabilities == {}


async def test_evaluation_work_item_completes_with_the_judge_verdict(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    item = next(entry for entry in mission.work_items if entry.plan_node_id == "evaluation")
    evaluation = mission.evaluations[-1]
    assert item.status == "completed"
    assert item.summary == f"Verdict: {evaluation.verdict}."
    assert item.model == "test-model"
    assert item.usage.input_tokens == 100
    assert next(row for row in mission.skill_invocations if row.work_item_id == item.id).skill_id == (
        "local/gtm-deliverable-judge"
    )


async def test_judge_failure_marks_the_evaluation_item_failed_not_queued(tmp_path: Path) -> None:
    agent_loop = _fresh(_ExplodingJudgeAgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "failed"
    item = next(entry for entry in mission.work_items if entry.plan_node_id == "evaluation")
    assert item.status == "failed"
    assert "judge turn exploded" in (item.summary or "")


async def test_judge_skill_resolution_failure_leaves_the_evaluation_item_failed_not_queued(
    tmp_path: Path,
) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    runner = RavenMissionRunner(service, agent_loop, resolver=_resolver_missing_judge_skill(tmp_path))
    await runner.run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "failed"
    item = next(entry for entry in mission.work_items if entry.plan_node_id == "evaluation")
    assert item.status == "failed"
    assert item.status != "queued"
    assert "gtm-deliverable-judge" in (item.summary or "")


async def test_node_timeout_fails_the_mission_and_closes_the_invocation(tmp_path: Path) -> None:
    agent_loop = _fresh(_StallingAgentLoop())
    service, mission_id = _planned(tmp_path, budget=BudgetPolicy(max_wall_clock_seconds=1))

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "failed"
    assert mission.work_items[0].status == "failed"
    assert "exceeded the 1-second execution limit" in (mission.work_items[0].summary or "")
    assert [row.outcome for row in mission.skill_invocations] == ["failed"]
    assert mission.artifacts == []


async def test_timed_out_node_bills_the_tokens_it_burned(tmp_path: Path) -> None:
    agent_loop = _fresh(_BillingThenStallingAgentLoop())
    service, mission_id = _planned(tmp_path, budget=BudgetPolicy(max_wall_clock_seconds=1))

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    item = mission.work_items[0]
    row = next(entry for entry in mission.skill_invocations if entry.work_item_id == item.id)
    assert row.outcome == "failed"
    assert (row.token_usage.input_tokens, row.token_usage.output_tokens) == (256, 4096)
    assert row.token_usage.cost_usd == 0.12
    assert (item.usage.input_tokens, item.usage.output_tokens) == (256, 4096)
    assert (mission.usage.input_tokens, mission.usage.output_tokens) == (256, 4096)
    assert mission.usage.cost_usd == 0.12


async def test_unrepairable_node_bills_the_draft_and_the_repair_turn(tmp_path: Path) -> None:
    agent_loop = _fresh(_BillingUnrepairableAgentLoop())
    service, mission_id = _planned(tmp_path)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    item = mission.work_items[0]
    row = next(entry for entry in mission.skill_invocations if entry.work_item_id == item.id)
    assert row.outcome == "failed"
    assert "fails contract" in (item.summary or "")
    assert (row.token_usage.input_tokens, row.token_usage.output_tokens) == (20, 10)
    assert (item.usage.input_tokens, item.usage.output_tokens) == (20, 10)
    assert (mission.usage.input_tokens, mission.usage.output_tokens) == (20, 10)


async def test_unresolvable_skill_marks_the_work_item_failed_with_the_skill_name(tmp_path: Path) -> None:
    agent_loop = _fresh(_AgentLoop())
    service, mission_id = _planned(tmp_path)

    def _break_first_node(mission):
        mission.plan.nodes[0].skill_refs = ["local/does-not-exist"]
        return mission

    service.store.mutate(mission_id, _break_first_node)

    await RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path)).run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "failed"
    assert mission.work_items[0].status == "failed"
    assert "local/does-not-exist" in (mission.work_items[0].summary or "")
    assert mission.skill_invocations == []


async def test_retry_resumes_from_the_last_artifact_and_increments_the_attempt(tmp_path: Path) -> None:
    agent_loop = _fresh(_FlakyPositioningAgentLoop())
    service, mission_id = _planned(tmp_path)
    runner = RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path))

    await runner.run(mission_id)

    failed = service.get_mission(mission_id)
    assert failed.status == "failed"
    assert [item.status for item in failed.work_items][:2] == ["completed", "failed"]
    assert len(failed.artifacts) == 1

    service.prepare_mission_retry(mission_id)
    await runner.run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "completed"
    assert all(item.status == "completed" for item in mission.work_items)
    assert mission.work_items[0].attempt == 0
    assert mission.work_items[1].attempt == 1
    assert len(mission.artifacts) == 6
    assert [row.outcome for row in mission.skill_invocations].count("failed") == 1


async def test_a_retry_leaves_the_failed_attempt_billed_and_the_total_matching_the_ledger(
    tmp_path: Path,
) -> None:
    agent_loop = _fresh(_BillingFlakyPositioningAgentLoop())
    service, mission_id = _planned(tmp_path)
    runner = RavenMissionRunner(service, agent_loop, resolver=_resolver(tmp_path))

    await runner.run(mission_id)

    failed = service.get_mission(mission_id)
    assert failed.status == "failed"
    assert failed.usage.cost_usd == pytest.approx(_ledger_totals(failed)[2])
    burned_before_the_retry = failed.usage.cost_usd

    service.prepare_mission_retry(mission_id)
    await runner.run(mission_id)

    mission = service.get_mission(mission_id)
    assert mission.status == "completed"
    # Raven Web reads the metrics tile off mission.usage and each node card off that
    # item's invocation rows, so the page only agrees with itself while the mission
    # total equals the whole ledger - including the attempt that failed.
    ledger_input, ledger_output, ledger_cost = _ledger_totals(mission)
    assert (mission.usage.input_tokens, mission.usage.output_tokens) == (ledger_input, ledger_output)
    assert mission.usage.cost_usd == pytest.approx(ledger_cost)
    assert mission.usage.cost_usd > burned_before_the_retry
    assert [row.outcome for row in mission.skill_invocations].count("failed") == 1


async def test_create_rejects_a_template_without_a_compiled_recipe(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))

    with pytest.raises(ConfigValidationError, match="template has no recipe"):
        await gtm_create(
            {
                "title": "Investigate a hypothesis",
                "objective": "Design a reproducible experiment.",
                "template_id": "ai_science",
            },
            service=service,
        )

    assert service.list_missions() == []


def test_artifact_completeness_requires_all_sections() -> None:
    complete = """## Findings
A
## Evidence and assumptions
B
## Recommended actions
C
## Risks and uncertainty
D
## Next steps
E
"""
    truncated = """## Findings
A
## Evidence and assumptions
B
## Recommended actions
C
"""

    assert validate_artifact(contract_for_artifact_kind(None), complete).ok
    assert not validate_artifact(contract_for_artifact_kind(None), truncated).ok


def test_artifact_summary_skips_section_heading() -> None:
    assert RavenMissionRunner._summary("## Findings\n- Concrete result") == "Concrete result"


def test_campaign_completeness_requires_execution_fields_and_fourteen_days() -> None:
    rows = "\n".join(f"| D{day} | Owner | Channel | Deliverable | CTA | Metric |" for day in range(1, 15))
    complete = f"""## Findings
Ready.
## Evidence and assumptions
Assumption.
## Recommended actions
| Day | Owner | Channel | Deliverable | CTA | Success metric |
| --- | --- | --- | --- | --- | --- |
{rows}
PR/KOL and B2B outreach, SEO/GEO, and CRO experiments.
## Risks and uncertainty
Risk.
## Next steps
Review.
"""

    contract = contract_for_artifact_kind("campaign_plan")
    assert validate_artifact(contract, complete).ok
    assert not validate_artifact(contract, complete.replace("| D14 |", "| Later |")).ok
