"""CLI tests for ``raven acp``."""

from __future__ import annotations

from typer.testing import CliRunner

from raven.acp.methods import PROTOCOL_VERSION
from raven.cli import acp_commands
from raven.cli.commands import app

runner = CliRunner()


def test_check_reports_readiness_without_touching_a_provider():
    result = runner.invoke(app, ["acp", "--check"])

    assert result.exit_code == 0
    assert str(PROTOCOL_VERSION) in result.stdout


def test_stdio_isolation_strips_third_party_tty_handlers(tmp_path, monkeypatch):
    """LiteLLM logs one DEBUG record per SSE chunk through its own stderr handler.

    An ACP host that does not drain stderr fills the pipe and blocks the agent
    mid-turn, so the handlers must be gone before any turn runs.
    """
    import logging

    import litellm  # noqa: F401  (import installs the handler under test)

    monkeypatch.setenv("HOME", str(tmp_path))
    snapshot = {name: list(logging.getLogger(name).handlers) for name in ("LiteLLM", "LiteLLM Router")}
    try:
        assert _tty_handlers("LiteLLM"), "test premise invalid: litellm installed no stderr handler"

        acp_commands._isolate_stdio()

        for name in ("LiteLLM", "LiteLLM Router"):
            assert not _tty_handlers(name), f"{name} still writes to the host's terminal"
    finally:
        for name, handlers in snapshot.items():
            logging.getLogger(name).handlers = handlers


def _tty_handlers(logger_name: str) -> list:
    import logging
    import sys

    return [
        handler
        for handler in logging.getLogger(logger_name).handlers
        if isinstance(handler, logging.StreamHandler) and getattr(handler, "stream", None) in (sys.stderr, sys.stdout)
    ]
