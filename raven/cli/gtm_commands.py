"""CLI and MCP entry points for persistent host-led GTM missions."""

from __future__ import annotations

import asyncio
import json
import shlex
from pathlib import Path
from typing import Any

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


def _agent_loop() -> Any:
    """Build the same AgentLoop that Raven Web executes missions with.

    ``raven web`` serves ``gtm.run`` through the RPC bring-up in
    ``cli/tui_commands.py``, so reusing that builder keeps a single
    provider-wiring path for mission execution instead of a second one here.
    """
    from raven.cli.tui_commands import _build_tui_agent_loop

    return _build_tui_agent_loop()


def _resolver() -> Any:
    from raven.gtm.runner import default_resolver

    return default_resolver()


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


@gtm_app.command("run")
def run_mission(mission_id: str, json_output: bool = typer.Option(False, "--json")) -> None:
    """Execute a compiled mission plan with the locally configured Raven model."""
    from raven.gtm.runner import RavenMissionRunner
    from raven.gtm.store import MissionNotFoundError
    from raven.tui_rpc.errors import RpcError

    service = _service()
    try:
        mission = service.get_mission(mission_id)
    except MissionNotFoundError as exc:
        console.print(f"[red]Mission was not found[/red] {mission_id}")
        raise typer.Exit(code=1) from exc
    if mission.plan is None:
        console.print(f"[red]Mission {mission.id} has no compiled plan.[/red]")
        console.print(
            "Compile one with the raven_mission_compile MCP tool, or create the mission from Raven Web, then run again."
        )
        raise typer.Exit(code=1)
    if mission.status == "completed" or (
        mission.work_items and all(item.status == "completed" for item in mission.work_items)
    ):
        console.print(f"[yellow]Mission has already completed[/yellow] {mission.id}")
        return
    if any(item.status != "queued" for item in mission.work_items):
        service.prepare_mission_retry(mission.id)
    try:
        agent_loop = _agent_loop()
    except RpcError as exc:
        console.print(f"[red]Raven AgentLoop is unavailable[/red] {exc}")
        console.print("Configure a provider and model with 'raven onboard' or from Raven Web, then run again.")
        raise typer.Exit(code=1) from exc
    asyncio.run(RavenMissionRunner(service, agent_loop, resolver=_resolver()).run(mission.id))
    mission = service.get_mission(mission.id)
    if json_output:
        _print_json(mission.model_dump(mode="json"))
    else:
        tokens = mission.usage.input_tokens + mission.usage.output_tokens
        console.print(f"[green]Mission {mission.status}[/green] {mission.id}")
        console.print(f"Artifacts {len(mission.artifacts)}, tokens {tokens}, cost ${mission.usage.cost_usd:.2f}")
    if mission.status == "failed":
        raise typer.Exit(code=1)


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
