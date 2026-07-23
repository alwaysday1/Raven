"""CLI tests for ``raven web`` commands."""

from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from raven.cli import web_commands


def _web_app() -> typer.Typer:
    app = typer.Typer()
    app.callback()(lambda: None)
    web_commands.register(app)
    return app


def _install_fake_next(tmp_path: Path) -> Path:
    entry = tmp_path / "node_modules" / "next" / "dist" / "bin" / "next"
    entry.parent.mkdir(parents=True)
    entry.touch()
    return entry


def test_web_check_reports_ready(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install_fake_next(tmp_path)
    monkeypatch.setattr(web_commands, "_UI_WEB_DIR", tmp_path)
    monkeypatch.setattr(web_commands, "find_node", lambda: ("/fake/node", (22, 1, 0)))

    result = CliRunner().invoke(_web_app(), ["web", "--check"])

    assert result.exit_code == 0
    assert "Raven Web ready" in result.stdout
    assert "Node 22.1.0" in result.stdout


def test_web_rejects_non_loopback_hostname() -> None:
    result = CliRunner().invoke(_web_app(), ["web", "--hostname", "0.0.0.0"])

    assert result.exit_code == 2
    assert "loopback hostnames only" in result.output


def test_web_launches_rpc_surface_with_workspace(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    entry = _install_fake_next(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    captured: dict = {}
    monkeypatch.chdir(workspace)
    monkeypatch.setattr(web_commands, "_UI_WEB_DIR", tmp_path)
    monkeypatch.setattr(web_commands, "find_node", lambda: ("/fake/node", (22, 1, 0)))
    monkeypatch.setattr(web_commands, "redirect_loguru_to_file", lambda *args, **kwargs: None)
    monkeypatch.setattr(web_commands, "_suppress_noisy_watchers", lambda: None)

    def _run(node_path, args, **kwargs):
        captured.update(node_path=node_path, args=args, **kwargs)
        return 0

    monkeypatch.setattr(web_commands, "run_subprocess_with_rpc", _run)

    result = CliRunner().invoke(_web_app(), ["web", "--no-open", "--port", "40123"])

    assert result.exit_code == 0
    assert captured["node_path"] == "/fake/node"
    assert captured["args"] == [str(entry), "dev", "-p", "40123", "-H", "127.0.0.1"]
    assert captured["surface_channel"] == "web"
    assert captured["extra_env"]["RAVEN_WEB_WORKSPACE"] == str(workspace)
