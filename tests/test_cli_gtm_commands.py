from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from raven.cli import gtm_commands
from raven.gtm.models import HostIdentity
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore
from tests.test_gtm_runner import _AgentLoop, _fresh, _planned, _resolver

runner = CliRunner()


def test_cli_creates_lists_and_advances_demo(tmp_path: Path, monkeypatch):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)

    created = runner.invoke(gtm_commands.gtm_app, ["demo", "--json"])
    assert created.exit_code == 0
    mission = json.loads(created.stdout)
    assert mission["leader"]["platform"] == "codex"
    assert len(mission["work_items"]) == 5

    advanced = runner.invoke(gtm_commands.gtm_app, ["advance", mission["id"], "--json"])
    assert advanced.exit_code == 0
    assert json.loads(advanced.stdout)["metadata"]["demo_stage"] == 1

    listed = runner.invoke(gtm_commands.gtm_app, ["list", "--json"])
    assert listed.exit_code == 0
    assert json.loads(listed.stdout)[0]["id"] == mission["id"]


def test_cli_create_supports_claude_code_leader(tmp_path: Path, monkeypatch):
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)

    result = runner.invoke(
        gtm_commands.gtm_app,
        [
            "create",
            "--title",
            "Raven Launch",
            "--objective",
            "Create a durable GTM organization",
            "--leader",
            "claude_code",
            "--json",
        ],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["leader"]["platform"] == "claude_code"


def test_cli_run_executes_a_compiled_mission_with_a_fake_agent_loop(tmp_path: Path, monkeypatch) -> None:
    service, mission_id = _planned(tmp_path)
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)
    monkeypatch.setattr(gtm_commands, "_agent_loop", lambda: _fresh(_AgentLoop()))
    monkeypatch.setattr(gtm_commands, "_resolver", lambda: _resolver(tmp_path))

    result = runner.invoke(gtm_commands.gtm_app, ["run", mission_id, "--json"])

    assert result.exit_code == 0
    mission = json.loads(result.stdout)
    assert mission["status"] == "completed"
    assert all(item["status"] == "completed" for item in mission["work_items"])
    assert len(mission["artifacts"]) == 6
    assert mission["evaluations"]


def test_cli_run_reports_a_missing_plan_instead_of_failing_obscurely(tmp_path: Path, monkeypatch) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)
    mission = service.create_mission(
        title="Promote Raven",
        objective="Refresh positioning.",
        brand="Raven",
        leader=HostIdentity(platform="codex", label="Codex"),
    )

    result = runner.invoke(gtm_commands.gtm_app, ["run", mission.id])

    assert result.exit_code == 1
    output = " ".join(result.stdout.split())
    assert "has no compiled plan" in output
    assert "raven_mission_compile" in output


def test_cli_run_reports_an_unknown_mission(tmp_path: Path, monkeypatch) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)

    result = runner.invoke(gtm_commands.gtm_app, ["run", "mission_missing"])

    assert result.exit_code == 1
    assert "mission_missing" in result.stdout


def test_cli_host_config_emits_codex_and_claude_integrations(tmp_path: Path, monkeypatch) -> None:
    service = GtmMissionService(GtmMissionStore(tmp_path / "missions.json"))
    monkeypatch.setattr(gtm_commands, "_service", lambda: service)
    monkeypatch.setattr(gtm_commands, "GtmMissionService", lambda: service)

    result = runner.invoke(
        gtm_commands.gtm_app,
        ["host-config", "--project-dir", str(tmp_path), "--json"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert "codex mcp add raven-gtm" in payload["codex_add_command"]
    assert payload["claude_project_config"]["mcpServers"]["raven-gtm"]["command"] == "uv"
    assert payload["shared_store"] == str(tmp_path / "missions.json")
