"""Typer command for the Raven Web local frontend."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser
from pathlib import Path

import typer

from raven.cli._log_file import redirect_loguru_to_file
from raven.cli.tui_commands import (
    _drop_watcher_spam,
    _is_abnormal_child_exit,
    _suppress_noisy_watchers,
    find_node,
    run_subprocess_with_rpc,
)


def _resolve_ui_web_dir() -> Path:
    source_dir = Path(__file__).resolve().parents[2] / "ui-web"
    bundled_dir = Path(__file__).resolve().parents[1] / "ui-web"
    return source_dir if (source_dir / "package.json").is_file() else bundled_dir


_UI_WEB_DIR = _resolve_ui_web_dir()
_MIN_NODE_VERSION = (22, 0, 0)


def _next_entry() -> Path:
    return _UI_WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"


def _open_when_ready(host: str, port: int) -> None:
    connect_host = "127.0.0.1" if host == "localhost" else host

    def _wait() -> None:
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection((connect_host, port), timeout=0.25):
                    webbrowser.open(f"http://{connect_host}:{port}")
                    return
            except OSError:
                time.sleep(0.2)

    threading.Thread(target=_wait, daemon=True).start()


def register(app: typer.Typer) -> None:
    @app.command("web")
    def web(
        port: int = typer.Option(30142, "--port", "-p", min=1, max=65535),
        hostname: str = typer.Option("127.0.0.1", "--hostname", "-H"),
        dev: bool = typer.Option(False, "--dev", help="Run the Next.js development server."),
        no_open: bool = typer.Option(False, "--no-open", help="Do not open a browser after startup."),
        check: bool = typer.Option(False, "--check", help="Validate the local Web UI runtime and exit."),
    ) -> None:
        """Launch Raven Web in a local browser."""
        if hostname not in {"127.0.0.1", "localhost", "::1"}:
            typer.echo("Raven Web currently accepts loopback hostnames only.", err=True)
            raise typer.Exit(code=2)

        node_path, version = find_node()
        if node_path is None or version is None or version < _MIN_NODE_VERSION:
            typer.echo("Raven Web requires Node.js >= 22.", err=True)
            raise typer.Exit(code=1)

        next_entry = _next_entry()
        if not _UI_WEB_DIR.is_dir() or not next_entry.is_file():
            typer.echo(
                f"Raven Web dependencies are missing. Run: npm --prefix {_UI_WEB_DIR} install",
                err=True,
            )
            raise typer.Exit(code=2)

        built = (_UI_WEB_DIR / ".next" / "BUILD_ID").is_file()
        mode = "dev" if dev or not built else "start"
        if check:
            typer.echo(f"Raven Web ready ({mode}, Node {'.'.join(map(str, version))})")
            return

        if mode == "dev" and not dev:
            typer.echo("Raven Web production build not found; starting the development server.")

        _suppress_noisy_watchers()
        redirect_loguru_to_file("web.log", retention=3, record_filter=_drop_watcher_spam)
        if not no_open:
            _open_when_ready(hostname, port)

        args = [str(next_entry), mode, "-p", str(port), "-H", hostname]
        exit_code = run_subprocess_with_rpc(
            node_path,
            args,
            cwd=_UI_WEB_DIR,
            surface_channel="web",
            handshake_timeout_s=30.0,
            extra_env={
                "PORT": str(port),
                "HOSTNAME": hostname,
                "RAVEN_WEB_WORKSPACE": str(Path.cwd()),
            },
        )
        if _is_abnormal_child_exit(exit_code):
            typer.echo(f"Raven Web exited with code {exit_code}. Logs: ~/.raven/logs/web.log", err=True)
        if exit_code:
            raise typer.Exit(code=exit_code)


__all__ = ["register"]
