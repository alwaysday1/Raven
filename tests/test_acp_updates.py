"""Raven wire event -> ACP ``session/update`` notification translation."""

import pytest

from raven.acp.updates import to_session_update, tool_kind


def test_token_delta_becomes_an_agent_message_chunk():
    update = to_session_update("s_1", {"type": "token.delta", "payload": {"text": "hello"}})

    assert update == {
        "sessionId": "s_1",
        "update": {
            "sessionUpdate": "agent_message_chunk",
            "content": {"type": "text", "text": "hello"},
        },
    }


def test_thinking_delta_becomes_an_agent_thought_chunk():
    update = to_session_update("s_1", {"type": "thinking.delta", "payload": {"text": "weighing options"}})

    assert update["update"] == {
        "sessionUpdate": "agent_thought_chunk",
        "content": {"type": "text", "text": "weighing options"},
    }


def test_tool_start_becomes_an_in_progress_tool_call():
    update = to_session_update(
        "s_1",
        {
            "type": "tool.start",
            "payload": {"tool_call_id": "call_7", "name": "read_file", "arguments": {"path": "a.md"}},
        },
    )

    assert update["update"] == {
        "sessionUpdate": "tool_call",
        "toolCallId": "call_7",
        "title": "read_file",
        "kind": "read",
        "status": "in_progress",
        "rawInput": {"path": "a.md"},
    }


def test_tool_complete_becomes_a_completed_update_carrying_the_preview():
    update = to_session_update(
        "s_1",
        {
            "type": "tool.complete",
            "payload": {"tool_call_id": "call_7", "result_preview": "# Title", "truncated": False},
        },
    )

    assert update["update"] == {
        "sessionUpdate": "tool_call_update",
        "toolCallId": "call_7",
        "status": "completed",
        "content": [{"type": "content", "content": {"type": "text", "text": "# Title"}}],
    }


@pytest.mark.parametrize("event_type", ["message.start", "message.complete", "error"])
def test_turn_lifecycle_events_carry_no_session_update(event_type):
    # Lifecycle resolves the pending session/prompt request's stopReason; ACP has
    # no session/update for it.
    assert to_session_update("s_1", {"type": event_type, "payload": {}}) is None


def test_unknown_event_types_are_dropped_rather_than_guessed():
    assert to_session_update("s_1", {"type": "cron.delivered", "payload": {"text": "ping"}}) is None


@pytest.mark.parametrize("event_type", ["token.delta", "thinking.delta"])
def test_empty_text_deltas_are_dropped(event_type):
    assert to_session_update("s_1", {"type": event_type, "payload": {"text": ""}}) is None


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("read_file", "read"),
        ("list_dir", "read"),
        ("write_file", "edit"),
        ("edit_file", "edit"),
        ("exec", "execute"),
        ("grep", "search"),
        ("find", "search"),
        ("web_search", "search"),
        ("deep_research", "search"),
        ("web_fetch", "fetch"),
        ("ask_user", "other"),
        ("mem_search", "other"),
    ],
)
def test_tool_kind_maps_raven_tool_names_to_acp_kinds(name, kind):
    assert tool_kind(name) == kind
