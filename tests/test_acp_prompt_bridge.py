"""PromptBridge: Raven's fire-and-forget turn lifecycle -> ACP prompt stopReason."""

import asyncio

import pytest

from raven.acp.bridge import PromptBridge, TurnFailedError
from raven.tui_rpc.errors import TurnInProgressError

_CANCELLED = {
    "type": "error",
    "payload": {"code": -32050, "message": "turn_cancelled", "reason": "cancelled_by_client"},
}


async def test_prompt_ends_with_end_turn_on_message_complete():
    bridge = PromptBridge()
    bridge.begin("s_1")
    waiter = asyncio.create_task(bridge.wait("s_1"))

    await bridge.feed("s_1", {"type": "message.complete", "payload": {"turn_id": "t_1", "usage": {}}})

    assert await waiter == "end_turn"


async def test_client_cancel_ends_the_prompt_with_cancelled_not_an_error():
    bridge = PromptBridge()
    bridge.begin("s_1")
    waiter = asyncio.create_task(bridge.wait("s_1"))

    await bridge.feed("s_1", _CANCELLED)

    assert await waiter == "cancelled"


async def test_turn_failure_raises_with_ravens_code_and_message_preserved():
    bridge = PromptBridge()
    bridge.begin("s_1")
    waiter = asyncio.create_task(bridge.wait("s_1"))

    await bridge.feed(
        "s_1",
        {
            "type": "error",
            "payload": {"code": -32008, "message": "model_not_available", "reason": "internal"},
        },
    )

    with pytest.raises(TurnFailedError) as excinfo:
        await waiter
    assert excinfo.value.code == -32008
    assert excinfo.value.message == "model_not_available"


async def test_streamed_deltas_leave_the_prompt_pending():
    bridge = PromptBridge()
    bridge.begin("s_1")
    waiter = asyncio.create_task(bridge.wait("s_1"))

    await bridge.feed("s_1", {"type": "token.delta", "payload": {"text": "partial"}})
    await asyncio.sleep(0)

    assert not waiter.done()
    waiter.cancel()


async def test_a_second_prompt_on_a_busy_session_is_rejected():
    bridge = PromptBridge()
    bridge.begin("s_1")

    with pytest.raises(TurnInProgressError):
        bridge.begin("s_1")


async def test_events_for_a_session_without_a_pending_prompt_are_ignored():
    bridge = PromptBridge()

    await bridge.feed("s_1", {"type": "message.complete", "payload": {}})


async def test_a_session_accepts_a_new_prompt_after_the_previous_one_ended():
    bridge = PromptBridge()
    bridge.begin("s_1")
    waiter = asyncio.create_task(bridge.wait("s_1"))
    await bridge.feed("s_1", {"type": "message.complete", "payload": {}})
    await waiter

    bridge.begin("s_1")
    second = asyncio.create_task(bridge.wait("s_1"))
    await bridge.feed("s_1", _CANCELLED)

    assert await second == "cancelled"


async def test_is_pending_tracks_whether_a_prompt_is_in_flight():
    bridge = PromptBridge()
    assert bridge.is_pending("s_1") is False

    bridge.begin("s_1")
    assert bridge.is_pending("s_1") is True

    waiter = asyncio.create_task(bridge.wait("s_1"))
    await bridge.feed("s_1", {"type": "message.complete", "payload": {}})
    await waiter
    assert bridge.is_pending("s_1") is False
