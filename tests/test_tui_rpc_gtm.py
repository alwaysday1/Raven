from __future__ import annotations

import json
from pathlib import Path

import pytest

from raven.gtm.activity import GtmMissionActivityReader
from raven.gtm.evidence import GtmEvidenceStore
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
    gtm_get,
    gtm_list,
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
