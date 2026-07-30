"""Bridge Raven's fire-and-forget turn lifecycle onto ACP's blocking prompt.

``turn.send`` returns the moment a turn is accepted and the reply arrives later as
events; ACP's ``session/prompt`` is one long-lived request that must resolve with a
stopReason once the turn is over. One pending future per session spans that gap.
"""

from __future__ import annotations

import asyncio
from typing import Any

from raven.tui_rpc.errors import RpcError, TurnInProgressError

# turn.cancel is the only emitter of this reason, and a cancelled turn is a
# normal ACP outcome rather than an error response.
_CANCELLED_REASON = "cancelled_by_client"


class TurnFailedError(RpcError):
    """A turn that ended in a way ACP has no stopReason for.

    Raven's own code and message are carried through so an ACP client sees the
    same error surface the TUI RPC face would give it.
    """

    def __init__(self, code: int, message: str, detail: str = "", data: dict[str, Any] | None = None):
        self._code = code
        self._message = message
        super().__init__(detail, data)

    @property
    def code(self) -> int:
        return self._code

    @property
    def message(self) -> str:
        return self._message


class PromptBridge:
    """Tracks one in-flight prompt per session."""

    def __init__(self) -> None:
        self._pending: dict[str, asyncio.Future[str]] = {}

    def begin(self, session_id: str) -> None:
        if session_id in self._pending:
            raise TurnInProgressError(f"session {session_id!r} already has a prompt in flight")
        self._pending[session_id] = asyncio.get_running_loop().create_future()

    def is_pending(self, session_id: str) -> bool:
        return session_id in self._pending

    async def wait(self, session_id: str) -> str:
        future = self._pending.get(session_id)
        if future is None:
            raise TurnFailedError(-32001, "session_not_found", f"no prompt in flight for {session_id!r}")
        try:
            return await future
        finally:
            self._pending.pop(session_id, None)

    async def feed(self, session_id: str, event: dict[str, Any]) -> None:
        future = self._pending.get(session_id)
        if future is None or future.done():
            return

        event_type = event.get("type")
        if event_type == "message.complete":
            future.set_result("end_turn")
            return

        if event_type == "error":
            payload = event.get("payload") or {}
            if payload.get("reason") == _CANCELLED_REASON:
                future.set_result("cancelled")
                return
            future.set_exception(
                TurnFailedError(
                    int(payload.get("code") or -32099),
                    str(payload.get("message") or "turn_failed"),
                    str(payload.get("detail") or ""),
                )
            )

    def abandon(self, session_id: str) -> None:
        """Drop a pending prompt without resolving it (connection teardown)."""
        future = self._pending.pop(session_id, None)
        if future is not None and not future.done():
            future.cancel()


__all__ = ["PromptBridge", "TurnFailedError"]
