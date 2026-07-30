"""ACP method handlers registered onto a JSON-RPC dispatcher.

v0 surface: ``initialize``, ``session/new``, ``session/prompt`` and the
``session/cancel`` notification. Filesystem, terminal, permission and elicitation
capabilities are deliberately not advertised - a client that respects the
``initialize`` handshake will not reach for them.
"""

from __future__ import annotations

from typing import Any, Protocol

from raven.acp.bridge import PromptBridge
from raven.tui_rpc.errors import RpcError, SessionNotFoundError

PROTOCOL_VERSION = 1


class InvalidParamsError(RpcError):
    """JSON-RPC's own -32602, raised for content this version cannot carry.

    ACP has its own error surface, so this stays out of the tui-ipc code table.
    """

    CODE = -32602
    MESSAGE = "invalid_params"


class AcpRuntime(Protocol):
    async def new_session(self, cwd: str) -> str: ...

    async def send_turn(self, session_id: str, text: str) -> None: ...

    async def cancel_turn(self, session_id: str) -> None: ...

    def has_session(self, session_id: str) -> bool: ...


def register_acp_methods(dispatcher: Any, *, runtime: AcpRuntime, bridge: PromptBridge) -> None:
    async def initialize(_params: dict[str, Any]) -> dict[str, Any]:
        return {
            # Per ACP: answer with the newest version this agent speaks; a client
            # asking for something newer steps down to it.
            "protocolVersion": PROTOCOL_VERSION,
            "agentCapabilities": {
                "loadSession": False,
                "promptCapabilities": {
                    "image": False,
                    "audio": False,
                    "embeddedContext": False,
                },
            },
            "authMethods": [],
        }

    async def session_new(params: dict[str, Any]) -> dict[str, Any]:
        cwd = params.get("cwd") or ""
        session_id = await runtime.new_session(cwd)
        return {"sessionId": session_id}

    async def session_prompt(params: dict[str, Any]) -> dict[str, Any]:
        session_id = params.get("sessionId") or ""
        if not runtime.has_session(session_id):
            raise SessionNotFoundError(f"unknown session {session_id!r}")

        text = _prompt_text(params.get("prompt") or [])
        bridge.begin(session_id)
        try:
            await runtime.send_turn(session_id, text)
            stop_reason = await bridge.wait(session_id)
        except BaseException:
            bridge.abandon(session_id)
            raise
        return {"stopReason": stop_reason}

    async def session_cancel(params: dict[str, Any]) -> dict[str, Any]:
        session_id = params.get("sessionId") or ""
        # A cancel that arrives after its prompt already resolved must not reach
        # the runtime: cancelling a finished turn would report a phantom
        # cancellation on the next one.
        if runtime.has_session(session_id) and bridge.is_pending(session_id):
            await runtime.cancel_turn(session_id)
        return {}

    dispatcher.register("initialize", initialize)
    dispatcher.register("session/new", session_new)
    dispatcher.register("session/prompt", session_prompt)
    dispatcher.register("session/cancel", session_cancel)


def _prompt_text(blocks: list[dict[str, Any]]) -> str:
    texts = []
    for block in blocks:
        if block.get("type") != "text":
            raise InvalidParamsError(f"content block {block.get('type')!r} is not supported by this version")
        texts.append(block.get("text") or "")
    return "\n".join(texts)


__all__ = ["PROTOCOL_VERSION", "AcpRuntime", "InvalidParamsError", "register_acp_methods"]
