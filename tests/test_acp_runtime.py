"""TurnRuntime: ACP sessions and prompts on top of the spine scheduler."""

import asyncio

import pytest

from raven.acp.runtime import TurnRuntime
from raven.spine import ChatType, Origin


class FakeHandle:
    def __init__(self) -> None:
        self.cancelled = False
        self._future: asyncio.Future = asyncio.get_running_loop().create_future()

    def cancel(self) -> None:
        self.cancelled = True
        if not self._future.done():
            self._future.set_result(None)

    async def result(self):
        return await self._future


class FakeScheduler:
    def __init__(self) -> None:
        self.requests: list = []
        self.handles: list[FakeHandle] = []

    def submit(self, request):
        self.requests.append(request)
        handle = FakeHandle()
        self.handles.append(handle)
        return handle


def _runtime() -> tuple[TurnRuntime, FakeScheduler, list[tuple[str, dict]]]:
    scheduler = FakeScheduler()
    seen: list[tuple[str, dict]] = []

    async def emit(session_id: str, event: dict) -> None:
        seen.append((session_id, event))

    runtime = TurnRuntime(submit=scheduler.submit)
    runtime.attach(emit)
    return runtime, scheduler, seen


async def test_new_session_mints_distinct_registered_ids():
    runtime, _, _ = _runtime()

    first = await runtime.new_session("/tmp/a")
    second = await runtime.new_session("/tmp/b")

    assert first != second
    assert runtime.has_session(first)
    assert runtime.has_session(second)
    assert not runtime.has_session("s_nope")


async def test_send_turn_submits_a_user_turn_on_the_acp_channel_keyed_by_session():
    runtime, scheduler, _ = _runtime()
    session_id = await runtime.new_session("/tmp/a")

    await runtime.send_turn(session_id, "summarize this")

    request = scheduler.requests[0]
    assert request.text == "summarize this"
    assert request.conversation == session_id
    assert request.origin is Origin.USER
    assert request.source.channel == "acp"
    assert request.source.chat_id == session_id
    assert request.source.chat_type is ChatType.DM


async def test_cancel_turn_cancels_the_live_handle_and_reports_it_as_cancelled():
    runtime, scheduler, seen = _runtime()
    session_id = await runtime.new_session("/tmp/a")
    await runtime.send_turn(session_id, "long job")

    await runtime.cancel_turn(session_id)

    assert scheduler.handles[0].cancelled is True
    assert seen == [
        (
            session_id,
            {
                "type": "error",
                "payload": {"code": -32050, "message": "turn_cancelled", "reason": "cancelled_by_client"},
            },
        )
    ]


async def test_cancel_turn_without_a_live_turn_emits_nothing():
    runtime, _, seen = _runtime()
    session_id = await runtime.new_session("/tmp/a")

    await runtime.cancel_turn(session_id)

    assert seen == []


async def test_a_session_can_run_a_second_turn_after_a_cancel():
    runtime, scheduler, _ = _runtime()
    session_id = await runtime.new_session("/tmp/a")
    await runtime.send_turn(session_id, "first")
    await runtime.cancel_turn(session_id)

    await runtime.send_turn(session_id, "second")

    assert [request.text for request in scheduler.requests] == ["first", "second"]


async def test_send_turn_for_an_unknown_session_is_refused():
    runtime, _, _ = _runtime()

    with pytest.raises(KeyError):
        await runtime.send_turn("s_nope", "hi")


async def test_the_spine_emitter_forwards_turn_events_to_the_attached_sink():
    runtime, _, seen = _runtime()
    session_id = await runtime.new_session("/tmp/a")

    await runtime.emitter.emit(session_id, {"type": "token.delta", "payload": {"text": "hi"}})

    assert seen == [(session_id, {"type": "token.delta", "payload": {"text": "hi"}})]


async def test_the_scheduler_can_be_bound_after_construction():
    scheduler = FakeScheduler()
    runtime = TurnRuntime()
    session_id = await runtime.new_session("/tmp/a")

    runtime.bind_submit(scheduler.submit)
    await runtime.send_turn(session_id, "hi")

    assert [request.text for request in scheduler.requests] == ["hi"]
