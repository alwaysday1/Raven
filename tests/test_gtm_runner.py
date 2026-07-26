from __future__ import annotations

from pathlib import Path

from raven.gtm.models import Artifact
from raven.gtm.runner import RavenMissionRunner
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore
from raven.tui_rpc.methods.gtm import gtm_create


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
        if usage_sink is not None:
            usage_sink.update({"prompt_tokens": 100, "completion_tokens": 40, "cost_usd": 0.01})
        if text_sink is not None:
            campaign_rows = "\n".join(
                f"| Day {day} | Owner | Channel | Deliverable | CTA | Metric |" for day in range(1, 15)
            )
            recommended_actions = (
                "Launch the measured experiment."
                if req.source.sender_id != "campaign_operator"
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
        if req.source.sender_id == "campaign_operator" and not req.conversation.endswith(":repair"):
            kwargs["text_sink"]["text"] = "## Findings\nIncomplete draft."
            kwargs["usage_sink"].update({"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.001})
            self.conversations.append(req.conversation)
            return
        await super().run_turn(req, emit, drain, **kwargs)


class _FailingReviewAgentLoop(_AgentLoop):
    async def run_turn(self, req, emit, drain, **kwargs):
        await super().run_turn(req, emit, drain, **kwargs)
        if req.source.sender_id == "growth_evaluator":
            kwargs["text_sink"]["text"] = kwargs["text_sink"]["text"].replace(
                "Evidence-backed result. Evaluation verdict: pass.",
                "Verdict: fail. The Mission objective is not fully delivered.",
            )


async def test_standalone_runner_delivers_artifacts_and_proposes_candidate(tmp_path: Path) -> None:
    agent_loop = _AgentLoop()
    agent_loop.iteration_budgets = []
    agent_loop.tool_modes = []
    agent_loop.output_budgets = []
    agent_loop.stream_modes = []
    agent_loop.conversations = []
    agent_loop.reasoning_efforts = []
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Create an evidence-based launch plan.",
            "template_id": "gtm",
        },
        service=service,
    )

    await RavenMissionRunner(service, agent_loop).run(created["mission"]["id"])

    mission = service.get_mission(created["mission"]["id"])
    assert mission.status == "completed"
    assert mission.leader.platform == "raven"
    assert len(mission.work_items) == 5
    assert all(worker.status == "completed" for worker in mission.work_items)
    assert all(worker.model == "test-model" for worker in mission.work_items)
    assert all(worker.provider == "openrouter" for worker in mission.work_items)
    assert len(mission.artifacts) == 5
    assert mission.usage.input_tokens == 500
    assert mission.evaluations[-1].verdict == "pass"
    assert mission.evaluations[-1].evaluator == "raven_independent_quality_gate"
    assert mission.evolutions[-1].status == "proposed"
    assert mission.capabilities == {}
    assert all("https://example.test/evidence" in artifact.evidence for artifact in mission.artifacts)
    assert agent_loop.iteration_budgets == [5, 1, 1, 1, 1]
    assert agent_loop.tool_modes == [True, False, False, False, False]
    assert agent_loop.output_budgets == [2048, 2048, 2048, 4096, 3072]
    assert agent_loop.stream_modes == [True, True, True, True, True]
    assert agent_loop.reasoning_efforts == [None, "none", "none", "none", "none"]
    assert all(conversation.endswith(":attempt:1") for conversation in agent_loop.conversations)


async def test_runner_repairs_incomplete_artifact_before_recording(tmp_path: Path) -> None:
    agent_loop = _RepairingAgentLoop()
    agent_loop.iteration_budgets = []
    agent_loop.tool_modes = []
    agent_loop.output_budgets = []
    agent_loop.stream_modes = []
    agent_loop.conversations = []
    agent_loop.reasoning_efforts = []
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Create an evidence-based launch plan.",
            "template_id": "gtm",
        },
        service=service,
    )

    await RavenMissionRunner(service, agent_loop).run(created["mission"]["id"])

    mission = service.get_mission(created["mission"]["id"])
    campaign = next(artifact for artifact in mission.artifacts if artifact.kind == "campaign_plan")
    assert mission.status == "completed"
    assert RavenMissionRunner._artifact_is_complete(campaign.content)
    assert any(conversation.endswith(":attempt:1:repair") for conversation in agent_loop.conversations)
    assert agent_loop.output_budgets[4] == 3072
    assert agent_loop.reasoning_efforts[4] == "none"


async def test_runner_does_not_propose_evolution_after_failed_review(tmp_path: Path) -> None:
    agent_loop = _FailingReviewAgentLoop()
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Create an evidence-based launch plan.",
            "template_id": "gtm",
        },
        service=service,
    )

    await RavenMissionRunner(service, agent_loop).run(created["mission"]["id"])

    mission = service.get_mission(created["mission"]["id"])
    assert mission.status == "completed"
    assert mission.evaluations[-1].verdict == "fail"
    assert mission.evaluations[-1].metrics["independent_review_ratio"] == 1
    assert mission.evolutions == []
    assert mission.capabilities == {}


async def test_create_supports_science_template(tmp_path: Path) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    result = await gtm_create(
        {
            "title": "Investigate a hypothesis",
            "objective": "Design a reproducible experiment.",
            "template_id": "ai_science",
        },
        service=service,
    )

    mission = result["mission"]
    assert mission["leader"]["platform"] == "raven"
    assert mission["metadata"]["template_id"] == "ai_science"
    assert [worker["role"] for worker in mission["work_items"]][0] == "literature_scout"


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

    assert RavenMissionRunner._artifact_is_complete(complete)
    assert not RavenMissionRunner._artifact_is_complete(truncated)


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

    assert RavenMissionRunner._artifact_is_complete(complete, "campaign_plan")
    assert not RavenMissionRunner._artifact_is_complete(complete.replace("| D14 |", "| Later |"), "campaign_plan")


def test_artifact_quality_recognizes_chinese_review_language() -> None:
    artifact = Artifact(
        kind="experiment_report",
        title="Launch evaluation",
        summary="独立质量评价",
        content="""## Findings
质量评价结论：通过。
## Evidence and assumptions
证据来源：https://example.test/evidence
## Recommended actions
建议继续验证。
## Risks and uncertainty
风险与假设仍需复核。
## Next steps
下一步进行回放测试。
""",
        producer_worker_id="worker_review",
        evidence=["https://example.test/evidence"],
    )

    quality = RavenMissionRunner._artifact_quality(artifact)

    assert quality == {"evidence": True, "actions": True, "risks": True, "structure": True}
