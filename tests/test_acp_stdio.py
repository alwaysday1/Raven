"""The stdio face: JSON-RPC frames in on one pipe, frames out on the other.

Exercises ``raven.acp.app.serve`` over an ``os.pipe()`` pair - the same fd-based
transport ``raven acp`` hands stdin/stdout to - with a fake runtime, so the wiring
is covered without a model provider.
"""

import asyncio
import json
import os

from raven.acp.app import serve
from raven.acp.methods import PROTOCOL_VERSION


class ScriptedRuntime:
    """Replays a canned turn: one streamed token, then completion."""

    def __init__(self) -> None:
        self.sessions: list[str] = []
        self._emit = None

    def attach(self, emit) -> None:
        self._emit = emit

    async def new_session(self, cwd: str) -> str:
        session_id = f"s_{len(self.sessions) + 1}"
        self.sessions.append(session_id)
        return session_id

    async def send_turn(self, session_id: str, text: str) -> None:
        await self._emit(session_id, {"type": "token.delta", "payload": {"text": f"echo: {text}"}})
        await self._emit(session_id, {"type": "message.complete", "payload": {"turn_id": "t_1"}})

    async def cancel_turn(self, session_id: str) -> None:
        await self._emit(
            session_id,
            {
                "type": "error",
                "payload": {"code": -32050, "message": "turn_cancelled", "reason": "cancelled_by_client"},
            },
        )

    def has_session(self, session_id: str) -> bool:
        return session_id in self.sessions


class Client:
    """Minimal ACP client over the two pipes."""

    def __init__(self) -> None:
        self._to_server_r, self._to_server_w = os.pipe()
        self._from_server_r, self._from_server_w = os.pipe()
        self._next_id = 0
        self._buffer = b""

    @property
    def server_fds(self) -> tuple[int, int]:
        return self._to_server_r, self._from_server_w

    def send(self, method: str, params: dict, *, notification: bool = False) -> int | None:
        frame: dict = {"jsonrpc": "2.0", "method": method, "params": params}
        frame_id = None
        if not notification:
            self._next_id += 1
            frame_id = self._next_id
            frame["id"] = frame_id
        os.write(self._to_server_w, json.dumps(frame).encode("utf-8") + b"\n")
        return frame_id

    async def recv(self, timeout: float = 5.0) -> dict:
        while b"\n" not in self._buffer:
            chunk = await asyncio.wait_for(asyncio.to_thread(os.read, self._from_server_r, 65536), timeout)
            if not chunk:
                raise AssertionError("server closed the pipe")
            self._buffer += chunk
        line, _, self._buffer = self._buffer.partition(b"\n")
        return json.loads(line)

    def close(self) -> None:
        for fd in (self._to_server_w, self._from_server_r):
            try:
                os.close(fd)
            except OSError:
                pass


async def _serve(client: Client, runtime: ScriptedRuntime) -> asyncio.Task:
    request_fd, notify_fd = client.server_fds
    task = asyncio.create_task(serve(runtime, request_fd=request_fd, notify_fd=notify_fd))
    await asyncio.sleep(0)
    return task


async def test_initialize_round_trips_over_the_pipes():
    client, runtime = Client(), ScriptedRuntime()
    task = await _serve(client, runtime)

    frame_id = client.send("initialize", {"protocolVersion": PROTOCOL_VERSION})
    response = await client.recv()

    assert response["id"] == frame_id
    assert response["result"]["protocolVersion"] == PROTOCOL_VERSION
    task.cancel()
    client.close()


async def test_a_prompt_streams_a_session_update_before_its_stop_reason():
    client, runtime = Client(), ScriptedRuntime()
    task = await _serve(client, runtime)
    client.send("initialize", {"protocolVersion": PROTOCOL_VERSION})
    await client.recv()
    client.send("session/new", {"cwd": "/tmp/project"})
    session_id = (await client.recv())["result"]["sessionId"]

    prompt_id = client.send("session/prompt", {"sessionId": session_id, "prompt": [{"type": "text", "text": "hi"}]})
    update = await client.recv()
    result = await client.recv()

    assert update == {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {
            "sessionId": session_id,
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": "echo: hi"},
            },
        },
    }
    assert result["id"] == prompt_id
    assert result["result"] == {"stopReason": "end_turn"}
    task.cancel()
    client.close()


async def test_a_cancel_notification_gets_no_response_and_ends_the_prompt():
    client, runtime = Client(), ScriptedRuntime()
    task = await _serve(client, runtime)
    client.send("session/new", {"cwd": "/tmp/project"})
    session_id = (await client.recv())["result"]["sessionId"]
    runtime_send = runtime.send_turn
    runtime.send_turn = _never_completing(runtime_send)  # type: ignore[method-assign]
    prompt_id = client.send("session/prompt", {"sessionId": session_id, "prompt": [{"type": "text", "text": "hi"}]})
    await asyncio.sleep(0.05)

    client.send("session/cancel", {"sessionId": session_id}, notification=True)
    result = await client.recv()

    assert result["id"] == prompt_id
    assert result["result"] == {"stopReason": "cancelled"}
    task.cancel()
    client.close()


def _never_completing(_original):
    async def send_turn(session_id: str, text: str) -> None:
        return None

    return send_turn
