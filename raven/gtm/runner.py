"""Standalone Raven leader for executing durable missions."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

from raven.gtm.models import Artifact, EvaluationResult, EvolutionProposal, UsageTotals
from raven.gtm.service import GtmMissionService
from raven.gtm.templates import get_template
from raven.spine.message import ChatType, Source
from raven.spine.turn import Origin, TurnRequest


_REQUIRED_ARTIFACT_HEADINGS = (
    "findings",
    "evidence and assumptions",
    "recommended actions",
    "risks and uncertainty",
    "next steps",
)
_REVIEW_ARTIFACT_KINDS = {"experiment_report", "evidence_evaluation", "reproducibility_report"}


class RavenMissionRunner:
    def __init__(self, service: GtmMissionService, agent_loop: Any) -> None:
        self.service = service
        self.agent_loop = agent_loop

    async def run(self, mission_id: str) -> None:
        mission = self.service.get_mission(mission_id)
        template = get_template(str(mission.metadata.get("template_id", "gtm")))
        worker_timeout_seconds = self._worker_timeout_seconds(mission)
        self.service.set_mission_status(mission_id, "active", message="Raven started the mission execution.")
        completed = 0
        try:
            for worker in self.service.get_mission(mission_id).workers:
                if worker.status == "completed":
                    completed += 1
                    continue
                worker_template = next(item for item in template.workers if item.role == worker.role)
                worker_max_output_tokens = self._worker_output_budget(
                    mission,
                    worker_template.artifact_kind,
                )
                max_tool_iterations = self._worker_iteration_budget(
                    mission,
                    worker,
                    tools_enabled=worker_template.tools_enabled,
                )
                self.service.configure_worker_runtime(
                    mission_id,
                    worker.id,
                    model=self.agent_loop.model,
                    provider=getattr(self.agent_loop.provider, "provider_name", type(self.agent_loop.provider).__name__),
                )
                self.service.update_worker(mission_id, worker.id, status="running")
                mission = self.service.get_mission(mission_id)
                attempt = self._worker_attempt(mission, worker.id)
                text_sink: dict[str, str] = {}
                usage_sink: dict[str, Any] = {}
                try:
                    async with asyncio.timeout(worker_timeout_seconds):
                        await self.agent_loop.run_turn(
                            TurnRequest(
                                origin=Origin.SUBAGENT,
                                source=Source(
                                    channel="mission",
                                    chat_id=mission.id,
                                    sender_id=worker.role,
                                    chat_type=ChatType.DM,
                                ),
                                text=self._task_capsule(
                                    mission,
                                    worker.task,
                                    worker.label,
                                    max_tool_iterations=max_tool_iterations,
                                    tools_enabled=worker_template.tools_enabled,
                                    artifact_kind=worker_template.artifact_kind,
                                ),
                                conversation=f"mission:{mission.id}:worker:{worker.id}:attempt:{attempt}",
                            ),
                            self._discard_event,
                            self._empty_drain,
                            stream=True,
                            usage_sink=usage_sink,
                            text_sink=text_sink,
                            max_iterations=max_tool_iterations,
                            tools_enabled=worker_template.tools_enabled,
                            max_output_tokens=worker_max_output_tokens,
                            reasoning_effort=None if worker_template.tools_enabled else "none",
                        )
                except TimeoutError as exc:
                    raise RuntimeError(
                        f"{worker.label} exceeded the {worker_timeout_seconds}-second execution limit"
                    ) from exc
                content = text_sink.get("text", "").strip()
                if not content:
                    raise RuntimeError(f"{worker.label} returned no artifact content")
                if not self._artifact_is_complete(content, worker_template.artifact_kind):
                    repair_text_sink: dict[str, str] = {}
                    repair_usage_sink: dict[str, Any] = {}
                    try:
                        async with asyncio.timeout(worker_timeout_seconds):
                            await self.agent_loop.run_turn(
                                TurnRequest(
                                    origin=Origin.SUBAGENT,
                                    source=Source(
                                        channel="mission",
                                        chat_id=mission.id,
                                        sender_id=worker.role,
                                        chat_type=ChatType.DM,
                                    ),
                                    text=self._repair_capsule(
                                        mission,
                                        worker.task,
                                        worker.label,
                                        content,
                                        artifact_kind=worker_template.artifact_kind,
                                    ),
                                    conversation=(
                                        f"mission:{mission.id}:worker:{worker.id}:attempt:{attempt}:repair"
                                    ),
                                ),
                                self._discard_event,
                                self._empty_drain,
                                stream=True,
                                usage_sink=repair_usage_sink,
                                text_sink=repair_text_sink,
                                max_iterations=2,
                                tools_enabled=False,
                                max_output_tokens=min(worker_max_output_tokens, 3072),
                                reasoning_effort="none",
                            )
                    except TimeoutError as exc:
                        raise RuntimeError(
                            f"{worker.label} artifact repair exceeded the {worker_timeout_seconds}-second execution limit"
                        ) from exc
                    content = repair_text_sink.get("text", "").strip()
                    if not content or not self._artifact_is_complete(content, worker_template.artifact_kind):
                        raise RuntimeError(f"{worker.label} returned an incomplete artifact after repair")
                    self._merge_usage(usage_sink, repair_usage_sink)
                usage = UsageTotals(
                    input_tokens=int(usage_sink.get("prompt_tokens", 0) or 0),
                    output_tokens=int(usage_sink.get("completion_tokens", 0) or 0),
                    cost_usd=float(usage_sink.get("cost_usd", 0.0) or 0.0),
                )
                artifact = Artifact(
                    kind=worker_template.artifact_kind,
                    title=worker_template.artifact_title,
                    summary=self._summary(content),
                    content=content,
                    producer_worker_id=worker.id,
                    evidence=self._evidence_refs(content, mission.artifacts),
                )
                self.service.add_artifact(mission_id, artifact)
                self.service.update_worker(
                    mission_id,
                    worker.id,
                    status="completed",
                    summary=artifact.summary,
                    usage=usage,
                )
                completed += 1
            self._evaluate_and_evolve(mission_id, template.capability, completed)
            self.service.set_mission_status(
                mission_id,
                "completed",
                message="Raven completed the mission and preserved every deliverable.",
            )
        except Exception as exc:
            mission = self.service.get_mission(mission_id)
            running = next((item for item in mission.workers if item.status == "running"), None)
            if running is not None:
                self.service.update_worker(mission_id, running.id, status="failed", summary=str(exc))
            self.service.set_mission_status(mission_id, "failed", message=f"Mission execution failed: {exc}")

    def _evaluate_and_evolve(self, mission_id: str, capability: str, completed: int) -> None:
        mission = self.service.get_mission(mission_id)
        total = len(mission.workers)
        artifact_ratio = len(mission.artifacts) / total if total else 0.0
        completion_ratio = completed / total if total else 0.0
        quality = [self._artifact_quality(artifact) for artifact in mission.artifacts]
        evidence_ratio = self._metric_ratio(quality, "evidence")
        action_ratio = self._metric_ratio(quality, "actions")
        risk_ratio = self._metric_ratio(quality, "risks")
        structure_ratio = self._metric_ratio(quality, "structure")
        review_verdict = self._independent_review_verdict(mission)
        review_ratio = float(review_verdict is not None)
        raw_score = round(
            completion_ratio * 0.15
            + artifact_ratio * 0.15
            + evidence_ratio * 0.2
            + action_ratio * 0.15
            + risk_ratio * 0.1
            + structure_ratio * 0.1
            + review_ratio * 0.15,
            2,
        )
        metric_verdict = "pass" if raw_score >= 0.75 else "improve" if raw_score >= 0.5 else "fail"
        if review_verdict == "fail":
            verdict = "fail"
            score = min(raw_score, 0.49)
        elif review_verdict == "improve" or review_verdict is None:
            verdict = "improve" if metric_verdict != "fail" else "fail"
            score = min(raw_score, 0.74)
        else:
            verdict = metric_verdict
            score = raw_score
        findings = [
            f"{completed} of {total} workers completed.",
            f"{len(mission.artifacts)} durable artifacts were recorded.",
            f"{round(evidence_ratio * 100)}% of artifacts contain traceable evidence or explicit evidence references.",
            f"{round(action_ratio * 100)}% include concrete actions and {round(risk_ratio * 100)}% disclose risks or uncertainty.",
        ]
        missing_evidence = [
            artifact.title for artifact, metrics in zip(mission.artifacts, quality, strict=True) if not metrics["evidence"]
        ]
        if missing_evidence:
            findings.append(f"Evidence needs improvement in: {', '.join(missing_evidence)}.")
        if review_ratio < 1.0:
            findings.append("The independent review artifact does not state an explicit pass, improve, or fail verdict.")
        else:
            findings.append(f"The independent review verdict is {review_verdict}.")
        evaluation = EvaluationResult(
            evaluator="raven_independent_quality_gate",
            verdict=verdict,
            score_before=0.0,
            score_after=score,
            findings=findings,
            metrics={
                "completion_ratio": completion_ratio,
                "artifact_ratio": artifact_ratio,
                "evidence_ratio": evidence_ratio,
                "action_ratio": action_ratio,
                "risk_ratio": risk_ratio,
                "structure_ratio": structure_ratio,
                "independent_review_ratio": review_ratio,
            },
        )
        self.service.record_evaluation(mission_id, evaluation)
        if verdict != "pass":
            return
        from_version = mission.capabilities.get(capability, "v1")
        proposal = EvolutionProposal(
            capability=capability,
            from_version=from_version,
            to_version=self._next_version(from_version),
            hypothesis="The verified execution pattern may improve future missions if it survives replay and canary evaluation.",
            evidence=[evaluation.id, *[artifact.id for artifact in mission.artifacts]],
        )
        self.service.propose_evolution(mission_id, proposal)

    @staticmethod
    def _task_capsule(
        mission: Any,
        task: str,
        label: str,
        *,
        max_tool_iterations: int,
        tools_enabled: bool,
        artifact_kind: str,
    ) -> str:
        prior = "\n\n".join(
            f"Artifact {artifact.id}: {artifact.title}\n{artifact.content[:4000]}" for artifact in mission.artifacts
        ) or "No prior artifacts."
        execution_guidance = (
            "Use Raven tools when they improve evidence quality. "
            f"You have at most {max_tool_iterations} model-tool rounds. Prioritize primary sources, avoid repeating failed searches, "
            "and synthesize immediately once enough evidence exists. If web_search is unavailable, do not replace it with repeated "
            "search-engine page fetches."
            if tools_enabled
            else "Do not call tools or repeat external research. Work only from the mission objective and prior artifacts, then produce one direct synthesis."
        )
        review_guidance = (
            "The first Findings bullet must start with exactly `Verdict: pass.`, `Verdict: improve.`, or `Verdict: fail.` and must judge whether the Mission objective is actually delivered, not merely whether the artifact format is complete. "
            if artifact_kind in _REVIEW_ARTIFACT_KINDS
            else ""
        )
        campaign_guidance = (
            "Under Recommended actions, include a compact 14-row Markdown table with Day, Owner, Channel, Deliverable, CTA, and Success metric columns. After the table, use no more than four bullets to cover the PR/KOL and B2B outreach sequence, SEO/GEO experiment, CRO experiment, milestones, and stop criteria. Produce the actual plan now and never defer a requested deliverable to another task. "
            if artifact_kind == "campaign_plan"
            else ""
        )
        length_guidance = (
            "Stay under 2200 Chinese characters or 1200 English words. "
            if artifact_kind == "campaign_plan"
            else "Stay under 900 Chinese characters or 500 English words. "
        )
        return (
            f"You are the {label} in a Raven durable Mission.\n\n"
            f"Mission objective: {mission.objective}\n"
            f"Your task: {task}\n\n"
            f"Prior evidence:\n{prior}\n\n"
            "Produce one self-contained Markdown artifact, not a conversational reply. "
            "Use exactly these five H2 headings in this order: Findings, Evidence and assumptions, Recommended actions, Risks and uncertainty, and Next steps. "
            "Do not add a title heading. Limit Findings to 2 bullets, Evidence and assumptions to 3 bullets, Recommended actions to 5 bullets, Risks and uncertainty to 3 bullets, and Next steps to 3 bullets. Keep every bullet to one sentence. "
            "Cite complete source URLs for factual claims. If a claim cannot be sourced, label it as an assumption. "
            "Do not claim that an action was executed unless a tool result proves it. "
            "Complete all five required sections before adding detail and never stop mid-sentence. "
            f"{length_guidance}"
            f"{review_guidance}"
            f"{campaign_guidance}"
            f"{execution_guidance}"
        )

    @staticmethod
    def _repair_capsule(
        mission: Any,
        task: str,
        label: str,
        draft: str,
        *,
        artifact_kind: str,
    ) -> str:
        review_guidance = (
            "The first Findings bullet must start with exactly `Verdict: pass.`, `Verdict: improve.`, or `Verdict: fail.` based on whether the Mission objective is actually delivered. "
            if artifact_kind in _REVIEW_ARTIFACT_KINDS
            else ""
        )
        campaign_guidance = (
            "Under Recommended actions, create the requested compact 14-row Day/Owner/Channel/Deliverable/CTA/Success metric table and concise PR/KOL, B2B, SEO/GEO, CRO, milestone, and stop-criteria actions now. Recommended actions may be derived from the Mission objective, but do not invent factual claims. Never defer these deliverables to another task. "
            if artifact_kind == "campaign_plan"
            else ""
        )
        format_guidance = (
            "Use at most 2 bullets outside the 14-row table in each section and keep every bullet to one sentence. Return only the artifact, finish every section, and stay under 2200 Chinese characters or 1200 English words."
            if artifact_kind == "campaign_plan"
            else "Use at most 2 bullets per section and one sentence per bullet. Return only the artifact, finish every section, and stay under 600 Chinese characters or 350 English words."
        )
        return (
            f"You are repairing the {label} artifact for this Mission.\n\n"
            f"Mission objective: {mission.objective}\n"
            f"Worker task: {task}\n\n"
            f"Incomplete draft:\n{draft[:5000]}\n\n"
            "Rewrite the complete artifact using only the draft and Mission objective. Do not call tools or add new factual claims. "
            "Return exactly five H2 sections in this order: Findings, Evidence and assumptions, Recommended actions, Risks and uncertainty, and Next steps. "
            f"{review_guidance}"
            f"{campaign_guidance}"
            "Keep complete source URLs already present in the draft, mark unsupported claims as assumptions, and never claim an external action was executed. "
            f"{format_guidance}"
        )

    @staticmethod
    def _worker_timeout_seconds(mission: Any) -> int:
        value = mission.metadata.get("worker_timeout_seconds", 180)
        if isinstance(value, bool) or not isinstance(value, int):
            return 180
        return min(max(value, 10), 900)

    @staticmethod
    def _max_tool_iterations(mission: Any) -> int:
        value = mission.metadata.get("max_tool_iterations", 5)
        if isinstance(value, bool) or not isinstance(value, int):
            return 5
        return min(max(value, 1), 20)

    @staticmethod
    def _worker_max_output_tokens(mission: Any) -> int:
        value = mission.metadata.get("worker_max_output_tokens", 2048)
        if isinstance(value, bool) or not isinstance(value, int):
            return 2048
        return min(max(value, 256), 4096)

    @classmethod
    def _worker_output_budget(cls, mission: Any, artifact_kind: str) -> int:
        base = cls._worker_max_output_tokens(mission)
        if artifact_kind == "campaign_plan":
            return max(base, 4096)
        if artifact_kind in _REVIEW_ARTIFACT_KINDS:
            return max(base, 3072)
        return base

    @classmethod
    def _worker_iteration_budget(cls, mission: Any, worker: Any, *, tools_enabled: bool) -> int:
        if not tools_enabled:
            return 1
        ceiling = cls._max_tool_iterations(mission)
        tier_budget = {
            "fast": 5,
            "balanced": 4,
            "premium": 3,
            "judge": 3,
        }.get(worker.model_tier, 3)
        return min(ceiling, tier_budget)

    @staticmethod
    def _worker_attempt(mission: Any, worker_id: str) -> int:
        return sum(
            1
            for event in mission.events
            if event.type == "worker.running" and event.data.get("worker_id") == worker_id
        )

    @staticmethod
    def _merge_usage(target: dict[str, Any], addition: dict[str, Any]) -> None:
        for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cost_usd"):
            target[key] = (target.get(key, 0) or 0) + (addition.get(key, 0) or 0)

    @staticmethod
    def _evidence_refs(content: str, prior_artifacts: list[Artifact]) -> list[str]:
        refs = [artifact.id for artifact in prior_artifacts[-3:]]
        refs.extend(url.rstrip(".,;:!?") for url in re.findall(r"https?://[^\s<>)\]}'\"]+", content))
        return list(dict.fromkeys(refs))

    @classmethod
    def _artifact_quality(cls, artifact: Artifact) -> dict[str, bool]:
        content = artifact.content.lower()
        external_evidence = any(ref.startswith(("http://", "https://")) for ref in artifact.evidence)
        linked_evidence = bool(artifact.evidence)
        return {
            "evidence": external_evidence
            or linked_evidence
            and cls._contains_any(content, ("evidence", "source", "assumption", "证据", "来源", "假设")),
            "actions": cls._contains_any(
                content,
                ("recommended action", "recommendation", "next step", "action plan", "建议", "下一步", "行动", "动作"),
            ),
            "risks": cls._contains_any(
                content,
                ("risk", "uncertainty", "limitation", "assumption", "风险", "不确定", "局限", "假设"),
            ),
            "structure": cls._artifact_is_complete(artifact.content, artifact.kind),
        }

    @classmethod
    def _artifact_is_complete(cls, content: str, artifact_kind: str | None = None) -> bool:
        headings = [line.lstrip("# ").strip().lower() for line in content.splitlines() if line.lstrip().startswith("#")]
        if not all(any(heading.startswith(required) for heading in headings) for required in _REQUIRED_ARTIFACT_HEADINGS):
            return False
        if artifact_kind == "campaign_plan":
            lowered = content.lower()
            days = {int(value) for value in re.findall(r"\bday\s*([1-9]|1[0-4])\b", lowered)}
            days.update(int(value) for value in re.findall(r"第\s*([1-9]|1[0-4])\s*天", content))
            if re.search(r"(?im)^\|\s*day\s*\|", content):
                days.update(int(value) for value in re.findall(r"(?im)^\|\s*d?([1-9]|1[0-4])\s*\|", content))
            return days == set(range(1, 15)) and all(
                cls._contains_any(lowered, terms)
                for terms in (
                    ("owner", "负责人"),
                    ("channel", "渠道"),
                    ("metric", "指标"),
                    ("pr", "kol"),
                    ("b2b",),
                    ("seo", "geo"),
                    ("cro",),
                )
            )
        if artifact_kind in _REVIEW_ARTIFACT_KINDS:
            return cls._extract_review_verdict(content) is not None
        return True

    @staticmethod
    def _contains_any(content: str, terms: tuple[str, ...]) -> bool:
        return any(term in content for term in terms)

    @staticmethod
    def _metric_ratio(metrics: list[dict[str, bool]], key: str) -> float:
        if not metrics:
            return 0.0
        return sum(1 for item in metrics if item[key]) / len(metrics)

    @classmethod
    def _independent_review_verdict(cls, mission: Any) -> str | None:
        review = next(
            (
                artifact
                for artifact in reversed(mission.artifacts)
                if artifact.kind in _REVIEW_ARTIFACT_KINDS
            ),
            None,
        )
        if review is None:
            return None
        return cls._extract_review_verdict(review.content)

    @classmethod
    def _extract_review_verdict(cls, content: str) -> str | None:
        content = content.lower()
        match = re.search(r"verdict\s*[:：]\s*(pass|improve|fail)\b", content)
        if match is not None:
            return match.group(1)
        for verdict, terms in {
            "pass": ("结论：通过", "结论:通过"),
            "improve": ("结论：需改进", "结论:需改进"),
            "fail": ("结论：失败", "结论:失败"),
        }.items():
            if cls._contains_any(content, terms):
                return verdict
        return None

    @staticmethod
    def _summary(content: str) -> str:
        for line in content.splitlines():
            if line.lstrip().startswith("#"):
                continue
            cleaned = line.strip().lstrip("#*- ").strip()
            if cleaned:
                return cleaned[:240]
        return "Artifact completed."

    @staticmethod
    def _next_version(version: str) -> str:
        if version.startswith("v") and version[1:].isdigit():
            return f"v{int(version[1:]) + 1}"
        return "v2"

    @staticmethod
    async def _discard_event(_event: Any) -> None:
        return None

    @staticmethod
    def _empty_drain() -> list[TurnRequest]:
        return []


AgentLoopFactory = Callable[[], Any]


__all__ = ["AgentLoopFactory", "RavenMissionRunner"]
