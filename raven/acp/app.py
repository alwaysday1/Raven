"""Assemble the ACP server over a pair of fds.

The runtime hands raw Raven turn events to the sink installed here; the sink is
the single place where an event both becomes a ``session/update`` notification and
resolves the pending ``session/prompt``, so the two can never disagree about a
turn's outcome.
"""

from __future__ import annotations

from typing import Any, Protocol

from raven.acp.bridge import PromptBridge
from raven.acp.methods import register_acp_methods
from raven.acp.updates import to_session_update
from raven.tui_rpc.dispatcher import Dispatcher
from raven.tui_rpc.server import RpcServer


class AttachableRuntime(Protocol):
    def attach(self, emit: Any) -> None: ...

    async def new_session(self, cwd: str) -> str: ...

    async def send_turn(self, session_id: str, text: str) -> None: ...

    async def cancel_turn(self, session_id: str) -> None: ...

    def has_session(self, session_id: str) -> bool: ...


async def serve(runtime: AttachableRuntime, *, request_fd: int, notify_fd: int) -> None:
    bridge = PromptBridge()
    dispatcher = Dispatcher()
    server = RpcServer(request_fd=request_fd, notify_fd=notify_fd, dispatcher=dispatcher)

    async def emit(session_id: str, event: dict[str, Any]) -> None:
        update = to_session_update(session_id, event)
        if update is not None:
            await server.send_frame({"jsonrpc": "2.0", "method": "session/update", "params": update})
        await bridge.feed(session_id, event)

    runtime.attach(emit)
    register_acp_methods(dispatcher, runtime=runtime, bridge=bridge)

    await server.serve_forever()


__all__ = ["AttachableRuntime", "serve"]
