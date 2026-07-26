from __future__ import annotations

import json
from pathlib import Path

import pytest

from raven.gtm.activity import GtmMissionActivityReader
from raven.gtm.evidence import GtmEvidenceStore
from raven.gtm.models import EvidenceRecord, HostIdentity, UsageTotals
from raven.gtm.recipes import SKILL_CATALOG
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import SkillResolver
from raven.gtm.store import GtmMissionStore
from raven.memory_engine.skill_local.registry import SkillRegistry
from raven.tui_rpc.errors import ConfigValidationError
from raven.tui_rpc.methods.gtm import (
    gtm_activity_list,
    gtm_create,
    gtm_demo_advance,
    gtm_demo_create,
    gtm_evidence_get,
    gtm_evidence_list,
    gtm_evidence_records,
    gtm_get,
    gtm_invocations_list,
    gtm_list,
    gtm_plan_get,
    gtm_plan_recompile,
    gtm_run,
    gtm_templates,
)

_BUILTIN_SKILLS = Path("raven/memory_engine/skills")


def _resolver(tmp_path: Path) -> SkillResolver:
    return SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS),
        catalog=SKILL_CATALOG,
    )


@pytest.fixture
def service(tmp_path: Path) -> GtmMissionService:
    return GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))


async def test_gtm_demo_rpc_creates_lists_and_reads_mission(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)
    mission = created["mission"]

    listed = await gtm_list({}, service=service)
    fetched = await gtm_get({"mission_id": mission["id"]}, service=service)

    assert [item["id"] for item in listed["missions"]] == [mission["id"]]
    assert fetched["mission"]["leader"]["platform"] == "codex"
    assert len(fetched["mission"]["work_items"]) == 5


async def test_gtm_demo_rpc_advances_to_handoff(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)

    advanced = await gtm_demo_advance(
        {"mission_id": created["mission"]["id"], "steps": 7},
        service=service,
    )

    mission = advanced["mission"]
    assert mission["status"] == "completed"
    assert mission["leader"]["platform"] == "claude_code"
    assert mission["evolutions"][-1]["status"] == "promoted"


async def test_gtm_rpc_rejects_invalid_params(service: GtmMissionService) -> None:
    with pytest.raises(ConfigValidationError):
        await gtm_get({}, service=service)

    with pytest.raises(ConfigValidationError):
        await gtm_demo_advance({"mission_id": "missing", "steps": 0}, service=service)


async def test_gtm_rpc_lists_templates_and_creates_raven_led_mission(
    service: GtmMissionService, tmp_path: Path
) -> None:
    templates = await gtm_templates({})
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Build and execute a launch plan.",
            "template_id": "gtm",
        },
        service=service,
        resolver=_resolver(tmp_path),
    )

    assert {item["id"] for item in templates["templates"]} == {"gtm"}
    assert created["mission"]["leader"]["platform"] == "raven"
    assert len(created["mission"]["work_items"]) == 5
    assert created["mission"]["work_items"][0]["plan_node_id"] == created["mission"]["work_items"][0]["role"]
    assert created["mission"]["metadata"]["worker_timeout_seconds"] == 180
    assert created["mission"]["metadata"]["max_tool_iterations"] == 5


async def test_gtm_templates_only_advertises_templates_that_have_a_recipe() -> None:
    from raven.gtm.templates import list_templates

    result = await gtm_templates({})

    advertised_ids = {item["id"] for item in result["templates"]}
    all_ids = {template.id for template in list_templates()}
    assert advertised_ids == {"gtm"}
    assert advertised_ids < all_ids


async def test_gtm_create_uses_the_injected_resolver_not_the_default_one(
    service: GtmMissionService, tmp_path: Path
) -> None:
    blocked_catalog = {
        qualified_id: entry.model_copy(update={"trust_state": "blocked"})
        for qualified_id, entry in SKILL_CATALOG.items()
    }
    resolver = SkillResolver(
        SkillRegistry(workspace=tmp_path, builtin_skills_dir=_BUILTIN_SKILLS),
        catalog=blocked_catalog,
    )

    with pytest.raises(ConfigValidationError, match="no installed candidate skill"):
        await gtm_create(
            {
                "title": "Promote Raven",
                "objective": "Build and execute a launch plan.",
                "template_id": "gtm",
            },
            service=service,
            resolver=resolver,
        )

    assert all(mission.plan is None for mission in service.list_missions())


async def test_gtm_rpc_rejects_invalid_worker_timeout(service: GtmMissionService, tmp_path: Path) -> None:
    with pytest.raises(ConfigValidationError, match="worker_timeout_seconds"):
        await gtm_create(
            {
                "title": "Promote Raven",
                "objective": "Build and execute a launch plan.",
                "template_id": "gtm",
                "worker_timeout_seconds": 0,
            },
            service=service,
            resolver=_resolver(tmp_path),
        )


async def test_gtm_rpc_rejects_invalid_tool_iteration_budget(service: GtmMissionService, tmp_path: Path) -> None:
    with pytest.raises(ConfigValidationError, match="max_tool_iterations"):
        await gtm_create(
            {
                "title": "Promote Raven",
                "objective": "Build and execute a launch plan.",
                "template_id": "gtm",
                "max_tool_iterations": 0,
            },
            service=service,
            resolver=_resolver(tmp_path),
        )


async def test_gtm_rpc_reads_local_evidence_screenshots(tmp_path: Path) -> None:
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    (evidence_root / "proof.png").write_bytes(b"proof")
    (evidence_root / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "screenshots": [
                    {
                        "id": "proof",
                        "title": "Mission proof",
                        "caption": "A real Raven Web state.",
                        "scenario": "execution",
                        "filename": "proof.png",
                        "mission_id": "mission_123",
                        "source_url": "http://127.0.0.1:30154/gtm",
                        "captured_at": "2026-07-25T12:00:00+00:00",
                        "order": 1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    store = GtmEvidenceStore(evidence_root)

    listed = await gtm_evidence_list({}, store=store)
    asset = await gtm_evidence_get({"evidence_id": "proof"}, store=store)

    assert listed["screenshots"][0]["mission_id"] == "mission_123"
    assert asset["content_type"] == "image/png"
    assert asset["data_base64"] == "cHJvb2Y="


async def test_gtm_rpc_reads_sanitized_mission_activity(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Build a launch plan.",
            "template_id": "gtm",
        },
        service=service,
        resolver=_resolver(tmp_path),
    )

    result = await gtm_activity_list(
        {"mission_id": created["mission"]["id"]},
        service=service,
        reader=GtmMissionActivityReader(tmp_path / "workspace"),
    )

    assert result == {"activity": []}


async def test_plan_get_returns_the_compiled_plan(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Promote Raven with a 14-day launch and outbound plan.",
            "template_id": "gtm",
        },
        service=service,
        resolver=_resolver(tmp_path),
    )
    mission_id = created["mission"]["id"]

    result = await gtm_plan_get({"mission_id": mission_id}, service=service)

    assert result["plan"]["recipe_id"] == "gtm.launch.v1"
    assert [node["id"] for node in result["plan"]["nodes"]][0] == "market_signals"
    assert result["plan"]["nodes"][0]["skill_refs"] == ["local/gtm-market-signals"]


async def test_plan_get_returns_none_before_a_plan_is_compiled(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)

    result = await gtm_plan_get({"mission_id": created["mission"]["id"]}, service=service)

    assert result["plan"] is None


async def test_plan_get_raises_for_a_missing_mission(service: GtmMissionService) -> None:
    with pytest.raises(ConfigValidationError):
        await gtm_plan_get({"mission_id": "missing"}, service=service)


async def test_invocations_list_is_empty_before_a_run(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {"title": "Promote Raven", "objective": "Refresh positioning.", "template_id": "gtm"},
        service=service,
        resolver=_resolver(tmp_path),
    )

    result = await gtm_invocations_list({"mission_id": created["mission"]["id"]}, service=service)

    assert result["invocations"] == []


async def test_evidence_records_lists_recorded_evidence(service: GtmMissionService) -> None:
    created = await gtm_demo_create({}, service=service)
    mission_id = created["mission"]["id"]
    service.record_evidence(
        mission_id,
        EvidenceRecord(
            source_url="https://example.com/report",
            excerpt="Example evidence excerpt.",
            retrieved_with="raven:fetch",
            content_digest="sha256:deadbeef",
        ),
    )

    result = await gtm_evidence_records({"mission_id": mission_id}, service=service)

    assert [record["source_url"] for record in result["records"]] == ["https://example.com/report"]


async def test_plan_recompile_replaces_work_items(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {"title": "Promote Raven", "objective": "Refresh positioning.", "template_id": "gtm"},
        service=service,
        resolver=_resolver(tmp_path),
    )
    mission_id = created["mission"]["id"]
    assert len(created["mission"]["work_items"]) == 4

    recompiled = await gtm_plan_recompile(
        {"mission_id": mission_id, "objective": "Promote Raven with a 14-day launch and content plan."},
        service=service,
        resolver=_resolver(tmp_path),
    )

    assert len(recompiled["mission"]["work_items"]) == 6
    assert recompiled["mission"]["plan"]["plan_version"] == 2


async def test_plan_recompile_resets_usage_totals(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {"title": "Promote Raven", "objective": "Refresh positioning.", "template_id": "gtm"},
        service=service,
        resolver=_resolver(tmp_path),
    )
    mission_id = created["mission"]["id"]
    item_id = created["mission"]["work_items"][0]["id"]
    service.update_work_item(
        mission_id,
        item_id,
        status="completed",
        usage=UsageTotals(input_tokens=100, output_tokens=50, cost_usd=1.0),
    )

    recompiled = await gtm_plan_recompile(
        {"mission_id": mission_id},
        service=service,
        resolver=_resolver(tmp_path),
    )

    assert recompiled["mission"]["usage"] == {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}


async def test_plan_recompile_refuses_while_a_work_item_is_running(
    service: GtmMissionService, tmp_path: Path
) -> None:
    created = await gtm_create(
        {"title": "Promote Raven", "objective": "Refresh positioning.", "template_id": "gtm"},
        service=service,
        resolver=_resolver(tmp_path),
    )
    mission_id = created["mission"]["id"]
    item_id = created["mission"]["work_items"][0]["id"]
    service.update_work_item(mission_id, item_id, status="running")

    with pytest.raises(ConfigValidationError, match="running"):
        await gtm_plan_recompile({"mission_id": mission_id}, service=service, resolver=_resolver(tmp_path))


async def test_plan_recompile_raises_for_a_missing_mission(service: GtmMissionService, tmp_path: Path) -> None:
    with pytest.raises(ConfigValidationError):
        await gtm_plan_recompile({"mission_id": "missing"}, service=service, resolver=_resolver(tmp_path))


async def test_plan_recompile_preserves_a_non_default_budget(service: GtmMissionService, tmp_path: Path) -> None:
    created = await gtm_create(
        {
            "title": "Promote Raven",
            "objective": "Refresh positioning.",
            "template_id": "gtm",
            "worker_timeout_seconds": 600,
            "max_tool_iterations": 12,
            "worker_max_output_tokens": 3000,
        },
        service=service,
        resolver=_resolver(tmp_path),
    )
    mission_id = created["mission"]["id"]

    recompiled = await gtm_plan_recompile(
        {"mission_id": mission_id},
        service=service,
        resolver=_resolver(tmp_path),
    )

    budget = recompiled["mission"]["plan"]["budget"]
    assert budget["max_wall_clock_seconds"] == 600
    assert budget["max_tool_iterations"] == 12
    assert budget["max_output_tokens"] == 3000
    assert recompiled["mission"]["plan"]["plan_version"] == 2


async def test_gtm_run_does_not_treat_a_plan_less_mission_as_completed(service: GtmMissionService) -> None:
    mission = service.create_mission(
        title="Promote Raven",
        objective="Refresh positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )

    with pytest.raises(ConfigValidationError) as exc_info:
        await gtm_run({"mission_id": mission.id}, service=service)

    assert "already completed" not in str(exc_info.value)
    assert "AgentLoop is unavailable" in str(exc_info.value)
