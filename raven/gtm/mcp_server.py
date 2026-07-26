"""MCP server that lets Codex and Claude Code control Raven GTM missions."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from raven.gtm.demo import GtmDemoRunner
from raven.gtm.models import (
    Artifact,
    BudgetPolicy,
    EvaluationResult,
    EvolutionProposal,
    GtmMission,
    HostIdentity,
    MissionPlan,
    UsageTotals,
    WorkItem,
)
from raven.gtm.planner import MissionPlanner, PlanCompilationError
from raven.gtm.runner import default_resolver
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import MissionHasRunningWorkItemsError, MissionNotFoundError


def _mission_not_found_error(mission_id: str) -> ValueError:
    return ValueError(f"mission was not found: {mission_id}")


def _get_mission(service: GtmMissionService, mission_id: str) -> GtmMission:
    try:
        return service.get_mission(mission_id)
    except MissionNotFoundError as exc:
        raise _mission_not_found_error(mission_id) from exc


def create_mcp_server(
    service: GtmMissionService | None = None,
    *,
    resolver: SkillResolver | None = None,
) -> FastMCP:
    mission_service = service or GtmMissionService()
    demo = GtmDemoRunner(mission_service)
    server = FastMCP(
        "Raven GTM",
        instructions=(
            "Codex or Claude Code remains the lead agent. Persist the organization in this order: list or create a "
            "mission, add and start work items, complete work items with measured usage, record artifacts, record an "
            "independent evaluation, propose an evidence-linked evolution, validate it, promote it, then hand off "
            "leadership when another host resumes. Never invent token or cost measurements."
        ),
    )

    @server.tool()
    def raven_gtm_list_missions() -> list[dict[str, Any]]:
        """Discover durable GTM missions before resuming or taking over one."""
        return [mission.model_dump(mode="json") for mission in mission_service.list_missions()]

    @server.tool()
    def raven_gtm_create_mission(
        title: str,
        objective: str,
        brand: str = "Raven",
        leader_platform: str = "codex",
        leader_label: str = "Codex",
        session_ref: str | None = None,
    ) -> dict[str, Any]:
        """Create a durable mission while keeping the calling host as its leader."""
        mission = mission_service.create_mission(
            title=title,
            objective=objective,
            brand=brand,
            leader=HostIdentity(
                platform=leader_platform,
                label=leader_label,
                session_ref=session_ref,
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_add_work_item(
        mission_id: str,
        role: str,
        label: str,
        task: str,
        model_tier: str,
        model: str,
        provider: str,
    ) -> dict[str, Any]:
        """Register a heterogeneous work item selected and executed by the host agent."""
        mission = mission_service.add_work_item(
            mission_id,
            WorkItem(
                role=role,
                label=label,
                task=task,
                model_tier=model_tier,
                model=model,
                provider=provider,
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_start_work_item(mission_id: str, work_item_id: str) -> dict[str, Any]:
        """Mark an added work item as running so Raven Web reflects live execution."""
        mission = mission_service.update_work_item(mission_id, work_item_id, status="running")
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_complete_work_item(
        mission_id: str,
        work_item_id: str,
        summary: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> dict[str, Any]:
        """Persist a work item result with measured token and cost usage."""
        mission = mission_service.update_work_item(
            mission_id,
            work_item_id,
            status="completed",
            summary=summary,
            usage=UsageTotals(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_record_artifact(
        mission_id: str,
        kind: str,
        title: str,
        summary: str,
        content: str,
        producer_worker_id: str | None = None,
        evidence: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist a durable deliverable and its evidence lineage."""
        mission = mission_service.add_artifact(
            mission_id,
            Artifact(
                kind=kind,
                title=title,
                summary=summary,
                content=content,
                producer_worker_id=producer_worker_id,
                evidence=evidence or [],
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_record_evaluation(
        mission_id: str,
        evaluator: str,
        verdict: str,
        findings: list[str],
        score_before: float | None = None,
        score_after: float | None = None,
        metrics: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """Record an independent outcome evaluation before capability evolution."""
        mission = mission_service.record_evaluation(
            mission_id,
            EvaluationResult(
                evaluator=evaluator,
                verdict=verdict,
                findings=findings,
                score_before=score_before,
                score_after=score_after,
                metrics=metrics or {},
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_propose_evolution(
        mission_id: str,
        capability: str,
        from_version: str,
        to_version: str,
        hypothesis: str,
        evidence: list[str],
    ) -> dict[str, Any]:
        """Propose a versioned capability change backed by artifact and evaluation evidence."""
        mission = mission_service.propose_evolution(
            mission_id,
            EvolutionProposal(
                capability=capability,
                from_version=from_version,
                to_version=to_version,
                hypothesis=hypothesis,
                evidence=evidence,
            ),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_set_evolution_status(
        mission_id: str,
        evolution_id: str,
        status: str,
        benchmark_delta: float | None = None,
    ) -> dict[str, Any]:
        """Advance an evolution through validated, canary, promoted, or rollback states."""
        mission = mission_service.set_evolution_status(
            mission_id,
            evolution_id,
            status=status,
            benchmark_delta=benchmark_delta,
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_handoff(
        mission_id: str,
        to_platform: str,
        to_label: str,
        reason: str,
        session_ref: str | None = None,
    ) -> dict[str, Any]:
        """Transfer leadership while preserving the complete mission organization."""
        mission = mission_service.handoff(
            mission_id,
            to_host=HostIdentity(platform=to_platform, label=to_label, session_ref=session_ref),
            reason=reason,
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_gtm_get_mission(mission_id: str) -> dict[str, Any]:
        """Read work items, artifacts, usage, evaluation, capabilities, and handoff history."""
        return _get_mission(mission_service, mission_id).model_dump(mode="json")

    @server.tool()
    def raven_gtm_create_sample_mission() -> dict[str, Any]:
        """Create the deterministic Promote Raven local sample."""
        return demo.create().model_dump(mode="json")

    @server.tool()
    def raven_gtm_advance_sample_mission(mission_id: str) -> dict[str, Any]:
        """Advance the deterministic local sample by one visible stage."""
        return demo.advance(mission_id).model_dump(mode="json")

    @server.tool()
    def raven_mission_create(objective: str, title: str = "", brand: str = "Raven") -> dict[str, Any]:
        """Create a durable mission through the same service layer Raven Web uses."""
        mission = mission_service.create_mission(
            title=title or objective[:80],
            objective=objective,
            brand=brand,
            leader=HostIdentity(platform="codex", label="Codex"),
        )
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_mission_compile(mission_id: str, objective: str = "") -> dict[str, Any]:
        """Compile or recompile the mission plan and replace its work items."""

        def compile_plan(mission: GtmMission, plan_version: int, budget: BudgetPolicy) -> MissionPlan:
            return MissionPlanner(resolver or default_resolver()).compile(
                mission_id=mission_id,
                objective=objective or mission.objective,
                plan_version=plan_version,
                budget=budget,
            )

        try:
            mission = mission_service.recompile_plan(mission_id, compile_plan)
        except MissionNotFoundError as exc:
            raise _mission_not_found_error(mission_id) from exc
        except MissionHasRunningWorkItemsError as exc:
            raise ValueError(f"mission cannot be recompiled while a work item is running: {mission_id}") from exc
        except PlanCompilationError as exc:
            raise ValueError(str(exc)) from exc
        return mission.model_dump(mode="json")

    @server.tool()
    def raven_mission_start(mission_id: str) -> dict[str, Any]:
        """Explain how to start execution, since the stdio MCP process owns no AgentLoop."""
        raise ValueError(
            "Starting execution requires a Raven runtime with a configured model. Compile the plan with "
            f"raven_mission_compile, then run 'raven gtm run {mission_id}' in the Raven project or start it from "
            "Raven Web; then poll raven_mission_status."
        )

    @server.tool()
    def raven_mission_status(mission_id: str) -> dict[str, Any]:
        """Report plan version, work item state, and usage without the full mission payload."""
        mission = _get_mission(mission_service, mission_id)
        return {
            "id": mission.id,
            "status": mission.status,
            "plan_version": mission.plan.plan_version if mission.plan else None,
            "work_items": [
                {"id": item.id, "role": item.role, "status": item.status, "skill_refs": item.skill_refs}
                for item in mission.work_items
            ],
            "artifact_kinds": [artifact.kind for artifact in mission.artifacts],
            "invocation_count": len(mission.skill_invocations),
            "usage": mission.usage.model_dump(mode="json"),
            "latest_verdict": mission.evaluations[-1].verdict if mission.evaluations else None,
        }

    @server.tool()
    def raven_artifact_list(mission_id: str) -> list[dict[str, Any]]:
        """List artifact summaries for a mission without their full content."""
        return [
            {
                "id": artifact.id,
                "kind": artifact.kind,
                "title": artifact.title,
                "summary": artifact.summary,
                "producer_invocation_id": artifact.producer_invocation_id,
                "evidence": artifact.evidence,
            }
            for artifact in _get_mission(mission_service, mission_id).artifacts
        ]

    @server.tool()
    def raven_artifact_get(mission_id: str, artifact_id: str) -> dict[str, Any]:
        """Fetch one artifact's full content by id."""
        mission = _get_mission(mission_service, mission_id)
        artifact = next((item for item in mission.artifacts if item.id == artifact_id), None)
        if artifact is None:
            raise ValueError(f"artifact was not found: {artifact_id}")
        return artifact.model_dump(mode="json")

    @server.tool()
    def raven_evaluation_run(mission_id: str) -> dict[str, Any]:
        """Explain how to run the independent judge, since it also needs a configured AgentLoop."""
        raise ValueError(
            "The independent judge runs at the end of a mission run and needs a Raven runtime with a configured "
            f"model. Run 'raven gtm run {mission_id}' in the Raven project or start the mission from Raven Web; "
            "then poll raven_mission_status."
        )

    return server


def run_mcp_server() -> None:
    create_mcp_server().run(transport="stdio")


__all__ = ["create_mcp_server", "run_mcp_server"]
