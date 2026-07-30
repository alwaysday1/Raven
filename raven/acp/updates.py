"""Raven wire event -> ACP ``session/update`` notification params.

Events with no ACP representation return None rather than an approximation: the
turn lifecycle (message.start / message.complete / error) resolves the pending
``session/prompt`` request instead (see :mod:`raven.acp.bridge`), and cron
delivery has no place in a client-driven prompt at all.
"""

from __future__ import annotations

from typing import Any

# ACP tool kinds drive the client's icon and its permission copy, so an unknown
# tool falls back to "other" instead of guessing a destructive kind.
_TOOL_KINDS = {
    "read_file": "read",
    "list_dir": "read",
    "write_file": "edit",
    "edit_file": "edit",
    "exec": "execute",
    "grep": "search",
    "find": "search",
    "web_search": "search",
    "deep_research": "search",
    "web_fetch": "fetch",
}

_TEXT_UPDATES = {
    "token.delta": "agent_message_chunk",
    "thinking.delta": "agent_thought_chunk",
}


def tool_kind(name: str) -> str:
    return _TOOL_KINDS.get(name, "other")


def to_session_update(session_id: str, event: dict[str, Any]) -> dict[str, Any] | None:
    event_type = event.get("type")
    payload = event.get("payload") or {}

    if event_type in _TEXT_UPDATES:
        text = payload.get("text") or ""
        if not text:
            return None
        return _wrap(
            session_id,
            {
                "sessionUpdate": _TEXT_UPDATES[event_type],
                "content": {"type": "text", "text": text},
            },
        )

    if event_type == "tool.start":
        name = payload.get("name") or ""
        return _wrap(
            session_id,
            {
                "sessionUpdate": "tool_call",
                "toolCallId": payload.get("tool_call_id") or "",
                "title": name,
                "kind": tool_kind(name),
                "status": "in_progress",
                "rawInput": payload.get("arguments") or {},
            },
        )

    if event_type == "tool.complete":
        preview = payload.get("result_preview") or ""
        return _wrap(
            session_id,
            {
                "sessionUpdate": "tool_call_update",
                "toolCallId": payload.get("tool_call_id") or "",
                "status": "completed",
                "content": [{"type": "content", "content": {"type": "text", "text": preview}}],
            },
        )

    return None


def _wrap(session_id: str, update: dict[str, Any]) -> dict[str, Any]:
    return {"sessionId": session_id, "update": update}


__all__ = ["to_session_update", "tool_kind"]
