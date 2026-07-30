"""ACP method handlers dispatched through the real JSON-RPC dispatcher."""

import asyncio

from raven.acp.bridge import PromptBridge
from raven.acp.methods import PROTOCOL_VERSION, register_acp_methods
from raven.tui_rpc.dispatcher import Dispatcher


class FakeRuntime:
    """Stands in for the agent loop: records calls, drives the bridge like the
    real turn path does (turn.cancel is what emits the cancelled error)."""

    def __init__(self, bridge: PromptBridge) -> None:
        self.bridge = bridge
        self.sessions: list[str] = []
        self.sent: list[tuple[str, str]] = []
        self.cancelled: list[str] = []
        self.cwds: list[str] = []

    async def new_session(self, cwd: str) -> str:
        self.cwds.append(cwd)
        session_id = f"s_{len(self.cwds)}"
        self.sessions.append(session_id)
        return session_id

    async def send_turn(self, session_id: str, text: str) -> None:
        self.sent.append((session_id, text))

    async def cancel_turn(self, session_id: str) -> None:
        self.cancelled.append(session_id)
        await self.bridge.feed(
            session_id,
            {
                "type": "error",
                "payload": {"code": -32050, "message": "turn_cancelled", "reason": "cancelled_by_client"},
            },
        )

    def has_session(self, session_id: str) -> bool:
        return session_id in self.sessions


def _wire() -> tuple[Dispatcher, FakeRuntime, PromptBridge]:
    bridge = PromptBridge()
    runtime = FakeRuntime(bridge)
    dispatcher = Dispatcher()
    register_acp_methods(dispatcher, runtime=runtime, bridge=bridge)
    return dispatcher, runtime, bridge


def _call(method: str, params: dict, frame_id: int = 1) -> dict:
    return {"jsonrpc": "2.0", "id": frame_id, "method": method, "params": params}


async def test_initialize_answers_with_the_supported_protocol_version():
    dispatcher, _, _ = _wire()

    response = await dispatcher.dispatch(_call("initialize", {"protocolVersion": PROTOCOL_VERSION}))

    assert response["result"]["protocolVersion"] == PROTOCOL_VERSION


async def test_initialize_negotiates_down_when_the_client_is_newer():
    dispatcher, _, _ = _wire()

    response = await dispatcher.dispatch(_call("initialize", {"protocolVersion": PROTOCOL_VERSION + 98}))

    assert response["result"]["protocolVersion"] == PROTOCOL_VERSION


async def test_initialize_advertises_no_filesystem_or_terminal_capability_in_v0():
    dispatcher, _, _ = _wire()

    result = (await dispatcher.dispatch(_call("initialize", {"protocolVersion": PROTOCOL_VERSION})))["result"]

    assert result["agentCapabilities"]["loadSession"] is False
    assert result["agentCapabilities"]["promptCapabilities"]["image"] is False
    assert result["authMethods"] == []


async def test_session_new_returns_the_runtime_session_id_and_passes_the_cwd():
    dispatcher, runtime, _ = _wire()

    response = await dispatcher.dispatch(_call("session/new", {"cwd": "/tmp/project", "mcpServers": []}))

    assert response["result"] == {"sessionId": "s_1"}
    assert runtime.cwds == ["/tmp/project"]


async def test_prompt_sends_the_text_blocks_and_resolves_with_the_turn_stop_reason():
    dispatcher, runtime, bridge = _wire()
    await dispatcher.dispatch(_call("session/new", {"cwd": "/tmp/project"}))

    pending = asyncio.create_task(
        dispatcher.dispatch(
            _call(
                "session/prompt",
                {
                    "sessionId": "s_1",
                    "prompt": [{"type": "text", "text": "hello"}, {"type": "text", "text": "world"}],
                },
            )
        )
    )
    await asyncio.sleep(0)
    await bridge.feed("s_1", {"type": "message.complete", "payload": {}})

    assert (await pending)["result"] == {"stopReason": "end_turn"}
    assert runtime.sent == [("s_1", "hello\nworld")]


async def test_cancel_ends_the_in_flight_prompt_with_cancelled():
    dispatcher, runtime, _ = _wire()
    await dispatcher.dispatch(_call("session/new", {"cwd": "/tmp/project"}))
    pending = asyncio.create_task(
        dispatcher.dispatch(_call("session/prompt", {"sessionId": "s_1", "prompt": [{"type": "text", "text": "hi"}]}))
    )
    await asyncio.sleep(0)

    await dispatcher.dispatch({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": "s_1"}})

    assert (await pending)["result"] == {"stopReason": "cancelled"}
    assert runtime.cancelled == ["s_1"]


async def test_prompt_for_an_unknown_session_is_rejected():
    dispatcher, _, _ = _wire()

    response = await dispatcher.dispatch(
        _call("session/prompt", {"sessionId": "s_missing", "prompt": [{"type": "text", "text": "hi"}]})
    )

    assert response["error"]["code"] == -32001


async def test_prompt_rejects_content_blocks_v0_does_not_advertise():
    dispatcher, _, _ = _wire()
    await dispatcher.dispatch(_call("session/new", {"cwd": "/tmp/project"}))

    response = await dispatcher.dispatch(
        _call("session/prompt", {"sessionId": "s_1", "prompt": [{"type": "image", "data": "..."}]})
    )

    assert response["error"]["code"] == -32602


async def test_cancel_without_a_prompt_in_flight_never_reaches_the_runtime():
    dispatcher, runtime, _ = _wire()
    await dispatcher.dispatch(_call("session/new", {"cwd": "/tmp/project"}))

    await dispatcher.dispatch({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": "s_1"}})

    assert runtime.cancelled == []
