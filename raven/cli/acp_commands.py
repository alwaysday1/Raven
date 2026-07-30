"""``raven acp`` — serve the Agent Client Protocol over stdio.

The client spawns this process and speaks newline-delimited JSON-RPC on the pipe
pair it gave us, so stdout carries protocol frames and nothing else.
"""

from __future__ import annotations

import asyncio

import typer

from raven.acp.methods import PROTOCOL_VERSION


def register(app: typer.Typer) -> None:
    @app.command("acp")
    def acp(
        check: bool = typer.Option(False, "--check", help="Report readiness and exit."),
    ) -> None:
        """Serve the Agent Client Protocol over stdio."""
        if check:
            typer.echo(f"Raven ACP ready (protocol version {PROTOCOL_VERSION})")
            return

        _isolate_stdio()
        asyncio.run(_serve_stdio())


def _isolate_stdio() -> None:
    """Keep every log line off the inherited stdio.

    stdout carries JSON-RPC frames, so a log line there corrupts the protocol.
    stderr matters just as much: LiteLLM emits one DEBUG record per SSE chunk
    through its own handler, and a host that does not drain stderr fills the pipe
    and blocks the agent mid-turn.
    """
    from raven.cli._log_file import _strip_tty_stream_handlers, redirect_loguru_to_file

    redirect_loguru_to_file("acp.log", retention=3)
    _strip_tty_stream_handlers()


async def _serve_stdio() -> None:
    from loguru import logger

    from raven.acp.app import serve
    from raven.acp.runtime import CHANNEL, TurnRuntime
    from raven.cli.tui_commands import _build_tui_agent_loop
    from raven.tui_rpc.spine import build_tui

    runtime = TurnRuntime()
    agent_loop = _build_tui_agent_loop()
    # Provider setup re-attaches LiteLLM's terminal handler, so strip again once
    # the loop (and its provider stack) exists.
    _isolate_stdio()
    scheduler, _hub, _turn_ids, teardown = build_tui(agent_loop, runtime.emitter, channel=CHANNEL)
    runtime.bind_submit(scheduler.submit)
    agent_loop.subagents.set_submit(scheduler.submit)

    # The memory backend may spawn a local EverOS server; starting it in the
    # background keeps `initialize` answerable inside a client's handshake window.
    backend_task = None
    if agent_loop.backend is not None:
        backend_task = asyncio.create_task(_start_backend(agent_loop))

    try:
        await serve(runtime, request_fd=0, notify_fd=1)
    finally:
        if backend_task is not None:
            backend_task.cancel()
        try:
            await teardown()
        except Exception:
            logger.exception("acp: spine teardown failed")
        if agent_loop.backend is not None:
            try:
                await agent_loop.backend.stop()
            except Exception:
                logger.exception("acp: memory backend stop failed")


async def _start_backend(agent_loop) -> None:
    from loguru import logger

    try:
        await agent_loop.backend.start()
    except Exception:
        logger.exception("acp: memory backend start failed; continuing with degraded memory")
