"""ACP sessions and prompts driven onto the spine scheduler.

Mirrors what ``turn.send`` / ``turn.cancel`` do for the TUI face, minus the
subscription registry: an ACP client is the single consumer of its own stdio
connection, so events go straight to the attached sink.

The scheduler is injected rather than built here - the CLI owns ``build_tui`` and
the agent loop, the same way ``raven tui`` does.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

from raven.spine import ChatType, Origin, Source, TurnHandle, TurnRequest

CHANNEL = "acp"

# turn.cancel's contract: a cancelled turn's only signal is this error event, and
# the sink stays silent on a cancelled TurnFailed to avoid a double report.
_CANCELLED_EVENT = {
    "type": "error",
    "payload": {"code": -32050, "message": "turn_cancelled", "reason": "cancelled_by_client"},
}

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]
Submit = Callable[[TurnRequest], TurnHandle]


class _SpineEmitter:
    """Satisfies the spine's emitter contract by forwarding onto the ACP sink.

    ``build_tui`` wants an emitter at construction time, but the sink only exists
    once the server is up, so the forward is resolved per call.
    """

    def __init__(self, forward: Emit) -> None:
        self._forward = forward

    async def emit(self, session_key: str, event: dict[str, Any]) -> None:
        await self._forward(session_key, event)


class TurnRuntime:
    def __init__(self, *, submit: Submit | None = None) -> None:
        self._submit = submit
        self._emit: Emit | None = None
        self._sessions: set[str] = set()
        self._active: dict[str, TurnHandle] = {}
        self.emitter = _SpineEmitter(self._fanout)

    def attach(self, emit: Emit) -> None:
        self._emit = emit

    def bind_submit(self, submit: Submit) -> None:
        self._submit = submit

    async def _fanout(self, session_id: str, event: dict[str, Any]) -> None:
        if self._emit is not None:
            await self._emit(session_id, event)

    async def new_session(self, cwd: str) -> str:
        session_id = f"acp_{uuid4().hex[:12]}"
        self._sessions.add(session_id)
        return session_id

    def has_session(self, session_id: str) -> bool:
        return session_id in self._sessions

    async def send_turn(self, session_id: str, text: str) -> None:
        if session_id not in self._sessions:
            raise KeyError(session_id)
        if self._submit is None:
            raise RuntimeError("TurnRuntime has no scheduler bound")
        request = TurnRequest(
            origin=Origin.USER,
            source=Source(
                channel=CHANNEL,
                chat_id=session_id,
                sender_id="user",
                chat_type=ChatType.DM,
            ),
            text=text,
            conversation=session_id,
        )
        self._active[session_id] = self._submit(request)

    async def cancel_turn(self, session_id: str) -> None:
        handle = self._active.pop(session_id, None)
        if handle is None:
            return
        handle.cancel()
        if self._emit is not None:
            await self._emit(session_id, _CANCELLED_EVENT)
        # Drain so the turn is provably unwound before the next prompt lands.
        await handle.result()


__all__ = ["CHANNEL", "TurnRuntime"]
