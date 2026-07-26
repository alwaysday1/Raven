"""CLI and MCP entry points for persistent host-led GTM missions."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from raven.gtm.demo import GtmDemoRunner
from raven.gtm.models import HostIdentity
from raven.gtm.service import GtmMissionService

gtm_app = typer.Typer(help="Manage persistent Raven missions and optional host handoffs.", no_args_is_help=True)
console = Console()


def _service() -> GtmMissionService:
    return GtmMissionService()


def _print_json(payload: dict | list) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))


@gtm_app.command("create")
def create_mission(
    title: str = typer.Option(..., "--title"),
    objective: str = typer.Option(..., "--objective"),
    brand: str = typer.Option("Raven", "--brand"),
    leader: str = typer.Option("codex", "--leader", help="codex, claude_code, or raven"),
    leader_label: str | None = typer.Option(None, "--leader-label"),
    session_ref: str | None = typer.Option(None, "--session-ref"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    mission = _service().create_mission(
        title=title,
        objective=objective,
        brand=brand,
        leader=HostIdentity(
            platform=leader,
            label=leader_label or leader.replace("_", " ").title(),
            session_ref=session_ref,
        ),
    )
    if json_output:
        _print_json(mission.model_dump(mode="json"))
        return
    console.print(f"[green]Created[/green] {mission.id} — {mission.title}")


@gtm_app.command("list")
def list_missions(json_output: bool = typer.Option(False, "--json")) -> None:
    missions = _service().list_missions()
    if json_output:
        _print_json([mission.model_dump(mode="json") for mission in missions])
        return
    table = Table(title="Raven GTM Missions")
    table.add_column("ID")
    table.add_column("Title")
    table.add_column("Leader")
    table.add_column("Status")
    table.add_column("Work items", justify="right")
    table.add_column("Artifacts", justify="right")
    for mission in missions:
        table.add_row(
            mission.id,
            mission.title,
            mission.leader.label,
            mission.status,
            str(len(mission.work_items)),
            str(len(mission.artifacts)),
        )
    console.print(table)


@gtm_app.command("show")
def show_mission(mission_id: str, json_output: bool = typer.Option(False, "--json")) -> None:
    mission = _service().get_mission(mission_id)
    if json_output:
        _print_json(mission.model_dump(mode="json"))
        return
    console.print_json(data=mission.model_dump(mode="json"))


@gtm_app.command("demo")
def create_demo(json_output: bool = typer.Option(False, "--json")) -> None:
    mission = GtmDemoRunner(_service()).create()
    if json_output:
        _print_json(mission.model_dump(mode="json"))
        return
    console.print(f"[green]Local sample created[/green] {mission.id}")
    console.print(f"Open Raven Web, then advance with: raven gtm advance {mission.id}")


@gtm_app.command("advance")
def advance_demo(mission_id: str, json_output: bool = typer.Option(False, "--json")) -> None:
    mission = GtmDemoRunner(_service()).advance(mission_id)
    if json_output:
        _print_json(mission.model_dump(mode="json"))
        return
    console.print(f"[cyan]Demo stage[/cyan] {mission.metadata.get('demo_stage', 0)}/7 — {mission.id}")


@gtm_app.command("handoff")
def handoff_mission(
    mission_id: str,
    to: str = typer.Option(..., "--to", help="codex, claude_code, or raven"),
    label: str | None = typer.Option(None, "--label"),
    reason: str = typer.Option("Continue the mission in another host agent.", "--reason"),
    session_ref: str | None = typer.Option(None, "--session-ref"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    mission = _service().handoff(
        mission_id,
        to_host=HostIdentity(
            platform=to,
            label=label or to.replace("_", " ").title(),
            session_ref=session_ref,
        ),
        reason=reason,
    )
    if json_output:
        _print_json(mission.model_dump(mode="json"))
        return
    console.print(f"[green]Handed off[/green] {mission.id} to {mission.leader.label}")


@gtm_app.command("mcp")
def serve_mcp() -> None:
    from raven.gtm.mcp_server import run_mcp_server

    run_mcp_server()


@gtm_app.command("host-config")
def host_config(
    project_dir: Path = typer.Option(Path.cwd(), "--project-dir", exists=True, file_okay=False),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    project_dir = project_dir.resolve()
    command = ["uv", "--directory", str(project_dir), "run", "raven", "gtm", "mcp"]
    payload = {
        "codex_add_command": shlex.join(["codex", "mcp", "add", "raven-gtm", "--", *command]),
        "claude_project_config": {
            "mcpServers": {
                "raven-gtm": {
                    "type": "stdio",
                    "command": "uv",
                    "args": ["run", "raven", "gtm", "mcp"],
                }
            }
        },
        "shared_store": str(GtmMissionService().store.path),
    }
    if json_output:
        _print_json(payload)
        return
    console.print("[bold]Codex[/bold]")
    console.print(payload["codex_add_command"])
    console.print("\n[bold]Claude Code[/bold]")
    console.print("Project config is already available at .mcp.json.")
    console.print(f"\n[bold]Shared Mission ledger[/bold]\n{payload['shared_store']}")


__all__ = ["gtm_app"]
