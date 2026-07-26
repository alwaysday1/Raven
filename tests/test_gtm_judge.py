from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from raven.gtm.judge import IndependentJudge, build_judge_capsule
from raven.gtm.models import Artifact, BudgetPolicy, EvidenceRecord, HostIdentity, MissionPlan, PlanNode
from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")


class _JudgeLoop:
    model = "test-judge"
    prompts: list[str]

    def __init__(self, verdict: str = "pass") -> None:
        self.verdict = verdict
        self.prompts = []
        self.max_output_tokens_seen: int | None = None

    class _Provider:
        provider_name = "openrouter"

    provider = _Provider()

    async def run_turn(self, req, emit, drain, **kwargs):
        del emit, drain
        self.prompts.append(req.text)
        self.max_output_tokens_seen = kwargs.get("max_output_tokens")
        kwargs["usage_sink"].update({"prompt_tokens": 90, "completion_tokens": 30, "cost_usd": 0.03})
        kwargs["text_sink"]["text"] = (
            f"## Findings\nVerdict: {self.verdict}. The objective is addressed.\n\n"
            "## Evidence and assumptions\nSource: https://example.test/a\n\n"
            "## Recommended actions\nShip the plan.\n\n"
            "## Risks and uncertainty\nAssumption: budget holds.\n\n"
            "## Next steps\nReview in a week."
        )


class _ChineseJudgeLoop(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del emit, drain
        self.prompts.append(req.text)
        kwargs["usage_sink"].update({"prompt_tokens": 90, "completion_tokens": 30, "cost_usd": 0.03})
        kwargs["text_sink"]["text"] = (
            "## Findings\n- 结论：通过。目标已达成。\n\n"
            "## Evidence and assumptions\n证据来源：https://example.test/a\n\n"
            "## Recommended actions\n建议继续验证。\n\n"
            "## Risks and uncertainty\n风险与假设仍需复核。\n\n"
            "## Next steps\n下一步进行回放测试。"
        )


class _ExplodingJudgeLoop(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain, kwargs
        raise RuntimeError("provider is down")


class _StallingJudgeLoop(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain, kwargs
        await asyncio.sleep(30)


class _StallingJudgeLoopWithPartialUsage(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del req, emit, drain
        kwargs["usage_sink"].update({"prompt_tokens": 12, "completion_tokens": 4, "cost_usd": 0.001})
        await asyncio.sleep(30)


class _MalformedFailJudgeLoop(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del emit, drain
        self.prompts.append(req.text)
        kwargs["usage_sink"].update({"prompt_tokens": 90, "completion_tokens": 30, "cost_usd": 0.03})
        kwargs["text_sink"]["text"] = (
            "## Findings\nVerdict: fail. The claim contradicts the cited evidence.\n\n"
            "## Evidence and assumptions\nSource: https://example.test/a\n\n"
            "## Recommended actions\nShip the plan.\n\n"
            "## Risks and uncertainty\nAssumption: budget holds."
        )  # missing the "## Next steps" heading, so the contract is invalid


class _MalformedPassJudgeLoop(_JudgeLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        del emit, drain
        self.prompts.append(req.text)
        kwargs["usage_sink"].update({"prompt_tokens": 90, "completion_tokens": 30, "cost_usd": 0.03})
        kwargs["text_sink"]["text"] = (
            "## Findings\nVerdict: pass. Objective met.\n\n"
            "## Evidence and assumptions\nSource: https://example.test/a\n\n"
            "## Recommended actions\nShip the plan.\n\n"
            "## Risks and uncertainty\nAssumption: budget holds."
        )  # missing the "## Next steps" heading, so the contract is invalid


def _mission(tmp_path: Path, *, with_evidence: bool = True) -> tuple[GtmMissionService, str]:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    mission = service.create_mission(
        title="Promote Raven",
        objective="Promote Raven with a positioning brief.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    service.set_mission_plan(
        mission.id,
        MissionPlan(
            mission_id=mission.id,
            recipe_id="gtm.launch.v1",
            objective_summary="Promote Raven.",
            required_artifact_kinds=["positioning_brief", "launch_evaluation"],
            nodes=[PlanNode(id="positioning", purpose="Position.", output_contract_kind="positioning_brief")],
        ),
    )
    service.add_artifact(
        mission.id,
        Artifact(
            kind="positioning_brief",
            title="Positioning brief",
            summary="Positioned.",
            content=(
                "## Findings\nPositioned against alternatives.\n\n"
                "## Evidence and assumptions\nSource: https://example.test/a\n\n"
                "## Recommended actions\nLead with durability.\n\n"
                "## Risks and uncertainty\nAssumption holds.\n\n"
                "## Next steps\nTest the message."
            ),
        ),
    )
    if with_evidence:
        service.record_evidence(
            mission.id,
            EvidenceRecord(
                source_url="https://example.test/a",
                retrieved_with="market_signal_search",
                excerpt="Durable missions.",
                content_digest="sha256:abc",
            ),
        )
    return service, mission.id


def _judge(
    tmp_path: Path,
    loop: _JudgeLoop,
    *,
    with_evidence: bool = True,
) -> tuple[IndependentJudge, str]:
    service, mission_id = _mission(tmp_path, with_evidence=with_evidence)
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    return IndependentJudge(service, loop, resolver=SkillResolver(registry, catalog=SKILL_CATALOG)), mission_id


def test_judge_records_a_verdict_and_evaluation_artifact(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("pass"))
    result = asyncio.run(judge.evaluate(mission_id))
    assert result.verdict == "pass"
    assert result.evaluator == "local/gtm-deliverable-judge"
    mission = judge.service.get_mission(mission_id)
    assert mission.evaluations[-1].id == result.id
    assert any(artifact.kind == "launch_evaluation" for artifact in mission.artifacts)


def test_judge_records_its_own_skill_invocation(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("pass"))
    asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    row = next(item for item in mission.skill_invocations if item.skill_id.endswith("gtm-deliverable-judge"))
    assert row.outcome == "success"
    assert row.content_digest.startswith("sha256:")
    evaluation_artifact = next(item for item in mission.artifacts if item.kind == "launch_evaluation")
    assert evaluation_artifact.producer_invocation_id == row.id
    assert evaluation_artifact.id in row.output_artifact_ids


def test_judge_reports_missing_required_artifacts(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("improve"))
    result = asyncio.run(judge.evaluate(mission_id))
    assert "launch_evaluation" not in result.missing_requirements
    assert result.objective_coverage == 1.0


def test_judge_capsule_excludes_activity_and_reasoning(tmp_path: Path) -> None:
    loop = _JudgeLoop("pass")
    judge, mission_id = _judge(tmp_path, loop)
    asyncio.run(judge.evaluate(mission_id))
    prompt = loop.prompts[0]
    assert "Positioned against alternatives." in prompt
    assert "https://example.test/a" in prompt
    assert "Durable missions." in prompt
    assert "ok=True" in prompt
    for leaked in (
        "work_item.",
        "skill.invoked",
        "mission.created",
        "MissionEvent",
        "producer_worker_id",
        "producer_invocation_id",
        "plan_node_id",
    ):
        assert leaked not in prompt


def test_judge_downgrades_when_a_required_artifact_is_absent(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("pass"))
    judge.service.set_mission_plan(
        mission_id,
        judge.service.get_mission(mission_id).plan.model_copy(
            update={"required_artifact_kinds": ["positioning_brief", "campaign_plan", "launch_evaluation"]}
        ),
    )
    result = asyncio.run(judge.evaluate(mission_id))
    assert result.verdict != "pass"
    assert "campaign_plan" in result.missing_requirements


def test_judge_honours_a_chinese_verdict(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _ChineseJudgeLoop())
    result = asyncio.run(judge.evaluate(mission_id))
    assert result.verdict == "pass"
    assert result.findings == ["结论：通过。目标已达成。"]


def test_judge_closes_its_invocation_when_the_turn_fails(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _ExplodingJudgeLoop())
    with pytest.raises(RuntimeError, match="provider is down"):
        asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    row = next(item for item in mission.skill_invocations if item.skill_id.endswith("gtm-deliverable-judge"))
    assert row.outcome == "failed"
    assert mission.evaluations == []
    assert [artifact.kind for artifact in mission.artifacts] == ["positioning_brief"]


def _with_budget(judge: IndependentJudge, mission_id: str, budget: BudgetPolicy) -> None:
    judge.service.set_mission_plan(
        mission_id,
        judge.service.get_mission(mission_id).plan.model_copy(update={"budget": budget}),
    )


def test_judge_timeout_closes_the_invocation_and_names_the_limit(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _StallingJudgeLoop())
    _with_budget(judge, mission_id, BudgetPolicy(max_wall_clock_seconds=0))
    with pytest.raises(RuntimeError, match="exceeded the 0-second execution limit"):
        asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    assert [row.outcome for row in mission.skill_invocations] == ["failed"]
    assert mission.evaluations == []


def test_judge_timeout_uses_a_default_when_the_mission_has_no_compiled_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("raven.gtm.judge._JUDGE_TIMEOUT_SECONDS", 0)
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    mission = service.create_mission(
        title="Promote Raven",
        objective="Promote Raven.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
    )
    registry = SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS)
    judge = IndependentJudge(service, _StallingJudgeLoop(), resolver=SkillResolver(registry, catalog=SKILL_CATALOG))
    with pytest.raises(RuntimeError, match="exceeded the 0-second execution limit"):
        asyncio.run(judge.evaluate(mission.id))


def test_judge_timeout_records_the_usage_billed_before_the_stall(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _StallingJudgeLoopWithPartialUsage())
    _with_budget(judge, mission_id, BudgetPolicy(max_wall_clock_seconds=0))
    with pytest.raises(RuntimeError, match="exceeded the 0-second execution limit"):
        asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    row = mission.skill_invocations[-1]
    assert row.outcome == "failed"
    assert row.token_usage.input_tokens == 12
    assert row.token_usage.output_tokens == 4
    assert row.token_usage.cost_usd == pytest.approx(0.001)


def test_judge_closes_its_invocation_when_recording_the_evaluation_fails(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("pass"))

    def _boom(*args, **kwargs):
        raise RuntimeError("store write failed")

    judge.service.record_evaluation = _boom  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="store write failed"):
        asyncio.run(judge.evaluate(mission_id))

    mission = judge.service.get_mission(mission_id)
    row = next(item for item in mission.skill_invocations if item.skill_id.endswith("gtm-deliverable-judge"))
    assert row.outcome == "failed"
    assert row.token_usage.input_tokens == 90
    assert row.token_usage.output_tokens == 30
    assert row.token_usage.cost_usd == pytest.approx(0.03)


def test_judge_bounds_output_tokens_to_the_mission_budget(tmp_path: Path) -> None:
    loop = _JudgeLoop("pass")
    judge, mission_id = _judge(tmp_path, loop)
    _with_budget(judge, mission_id, BudgetPolicy(max_output_tokens=8192))
    asyncio.run(judge.evaluate(mission_id))
    assert loop.max_output_tokens_seen == 8192


def test_evaluation_artifact_evidence_falls_back_to_the_reviewed_artifacts(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _JudgeLoop("pass"), with_evidence=False)
    asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    reviewed = next(item for item in mission.artifacts if item.kind == "positioning_brief")
    evaluation_artifact = next(item for item in mission.artifacts if item.kind == "launch_evaluation")
    assert mission.evidence_records == []
    assert evaluation_artifact.evidence == [reviewed.id]


def test_capsule_builder_lists_required_kinds_and_cost() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=["positioning_brief"],
        artifacts=[],
        evidence=[],
        usage_cost_usd=1.25,
        skill_body="# Judge",
    )
    assert "positioning_brief" in capsule
    assert "1.25" in capsule
    assert "# Judge" in capsule


def test_capsule_builder_includes_evidence_excerpt() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=[],
        artifacts=[],
        evidence=[
            EvidenceRecord(
                source_url="https://example.test/pricing",
                retrieved_with="market_signal_search",
                excerpt="Competitor X prices at $40 per seat per month.",
                content_digest="sha256:abc",
            )
        ],
        usage_cost_usd=0.0,
        skill_body="# Judge",
    )
    assert "$40 per seat per month" in capsule


def test_capsule_builder_reports_a_failing_artifacts_missing_sections() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=[],
        artifacts=[
            Artifact(
                kind="positioning_brief",
                title="Positioning brief",
                summary="Incomplete.",
                content="## Findings\nOnly one section.",
            )
        ],
        evidence=[],
        usage_cost_usd=0.0,
        skill_body="# Judge",
    )
    assert "ok=False" in capsule
    assert "next steps" in capsule


def _market_signal_report_content(*, with_source_url: bool) -> str:
    evidence_line = "Source: https://example.test/a" if with_source_url else "Search volume is rising."
    return (
        "## Findings\nSignal observed.\n\n"
        f"## Evidence and assumptions\n{evidence_line}\n\n"
        "## Recommended actions\nInvestigate further.\n\n"
        "## Risks and uncertainty\nAssumption holds.\n\n"
        "## Next steps\nReview weekly."
    )


def test_capsule_reports_a_source_less_market_signal_report_as_failing_source_urls() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=[],
        artifacts=[
            Artifact(
                kind="market_signal_report",
                title="Market signal report",
                summary="No sources.",
                content=_market_signal_report_content(with_source_url=False),
            )
        ],
        evidence=[],
        usage_cost_usd=0.0,
        skill_body="# Judge",
    )
    assert "ok=False" in capsule
    assert "failed_validators=[source_urls]" in capsule


def test_capsule_reports_a_sourced_market_signal_report_as_passing() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=[],
        artifacts=[
            Artifact(
                kind="market_signal_report",
                title="Market signal report",
                summary="Sourced.",
                content=_market_signal_report_content(with_source_url=True),
            )
        ],
        evidence=[],
        usage_cost_usd=0.0,
        skill_body="# Judge",
    )
    assert "ok=True" in capsule
    assert "ok=False" not in capsule


def test_capsule_builder_includes_elapsed_time() -> None:
    capsule = build_judge_capsule(
        objective="Promote Raven.",
        required_kinds=[],
        artifacts=[],
        evidence=[],
        usage_cost_usd=0.0,
        skill_body="# Judge",
        elapsed_seconds=125.4,
    )
    assert "125.4" in capsule


def test_judge_keeps_a_stated_fail_verdict_despite_a_malformed_artifact(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _MalformedFailJudgeLoop())
    result = asyncio.run(judge.evaluate(mission_id))
    assert result.verdict == "fail"


def test_judge_caps_a_stated_pass_verdict_to_improve_on_a_malformed_artifact(tmp_path: Path) -> None:
    judge, mission_id = _judge(tmp_path, _MalformedPassJudgeLoop())
    result = asyncio.run(judge.evaluate(mission_id))
    assert result.verdict == "improve"


def test_final_verdict_missing_or_empty_forces_fail_regardless_of_stated() -> None:
    assert IndependentJudge._final_verdict("pass", missing=["campaign_plan"], content="x", contract_ok=True) == "fail"
    assert IndependentJudge._final_verdict("pass", missing=[], content="", contract_ok=True) == "fail"


def test_final_verdict_stated_fail_stays_fail_even_if_contract_invalid() -> None:
    assert IndependentJudge._final_verdict("fail", missing=[], content="x", contract_ok=False) == "fail"


def test_final_verdict_unparseable_caps_to_improve() -> None:
    assert IndependentJudge._final_verdict(None, missing=[], content="x", contract_ok=True) == "improve"
    assert IndependentJudge._final_verdict(None, missing=[], content="x", contract_ok=False) == "improve"


def test_final_verdict_stated_pass_caps_to_improve_when_contract_invalid() -> None:
    assert IndependentJudge._final_verdict("pass", missing=[], content="x", contract_ok=False) == "improve"


def test_final_verdict_stated_verdict_stands_when_contract_ok() -> None:
    assert IndependentJudge._final_verdict("pass", missing=[], content="x", contract_ok=True) == "pass"
    assert IndependentJudge._final_verdict("improve", missing=[], content="x", contract_ok=True) == "improve"
