from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from raven.cli import gtm_commands
from raven.gtm.service import GtmMissionService
from raven.gtm.store import GtmMissionStore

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
