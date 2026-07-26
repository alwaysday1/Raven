from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from raven.gtm.judge import IndependentJudge, build_judge_capsule
from raven.gtm.models import Artifact, EvidenceRecord, HostIdentity, MissionPlan, PlanNode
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

    class _Provider:
        provider_name = "openrouter"

    provider = _Provider()

    async def run_turn(self, req, emit, drain, **kwargs):
        del emit, drain
        self.prompts.append(req.text)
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


def test_judge_timeout_closes_the_invocation_and_names_the_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("raven.gtm.judge._JUDGE_TIMEOUT_SECONDS", 0)
    judge, mission_id = _judge(tmp_path, _StallingJudgeLoop())
    with pytest.raises(RuntimeError, match="exceeded the 0-second execution limit"):
        asyncio.run(judge.evaluate(mission_id))
    mission = judge.service.get_mission(mission_id)
    assert [row.outcome for row in mission.skill_invocations] == ["failed"]
    assert mission.evaluations == []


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
