"""Sanitized activity projections for durable GTM missions."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from raven.config.paths import get_workspace_path
from raven.gtm.models import GtmMission, WorkItem

_MISSION_ID_RE = re.compile(r"^mission_[A-Za-z0-9]+$")
_WRITE_SUCCESS_RE = re.compile(r"Successfully wrote (\d+) bytes to (.+?)(?:\n|$)")


class MissionActivityEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    work_item_id: str
    work_item_label: str
    attempt: int
    sequence: int
    tool_name: str
    status: Literal["succeeded", "failed"]
    summary: str
    target: str | None = None
    captured_at: str | None = None
    verified: bool = False
    bytes_written: int | None = None


class GtmMissionActivityReader:
    def __init__(self, workspace: Path | None = None) -> None:
        self.workspace = workspace or get_workspace_path()
        self.sessions_dir = self.workspace / "sessions" / "mission"

    def list(self, mission: GtmMission) -> list[MissionActivityEntry]:
        if not _MISSION_ID_RE.fullmatch(mission.id) or not self.sessions_dir.is_dir():
            return []
        # The runner keys each node turn on mission:<id>:node:<node>:invocation:<id>,
        # which SessionManager folds into one filename per invocation. The node id is
        # what survives, so a work item is found through its plan node rather than
        # read out of the name.
        by_node = {f"_node_{item.plan_node_id or item.role}_invocation_": item for item in mission.work_items}
        entries: list[MissionActivityEntry] = []
        for path in sorted(self.sessions_dir.glob(f"{mission.id}_node_*.jsonl")):
            item = next((value for token, value in by_node.items() if token in path.name), None)
            if item is None:
                continue
            entries.extend(self._read_file(path, item))
        return sorted(entries, key=lambda item: (item.captured_at or "", item.work_item_id, item.sequence))

    def _read_file(self, path: Path, work_item: WorkItem) -> list[MissionActivityEntry]:
        work_item_id = work_item.id
        attempt = work_item.attempt
        pending: dict[str, dict[str, Any]] = {}
        entries: list[MissionActivityEntry] = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []
        for sequence, raw_line in enumerate(lines, start=1):
            try:
                message = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            if message.get("role") == "assistant":
                for tool_call in message.get("tool_calls") or []:
                    call_id = str(tool_call.get("id") or "")
                    function = tool_call.get("function") or {}
                    arguments = self._arguments(function.get("arguments"))
                    if call_id:
                        pending[call_id] = {
                            "tool_name": str(function.get("name") or "tool"),
                            "target": self._target(str(function.get("name") or "tool"), arguments),
                            "captured_at": message.get("timestamp"),
                        }
                continue
            if message.get("role") != "tool":
                continue
            call_id = str(message.get("tool_call_id") or "")
            call = pending.get(call_id, {})
            tool_name = str(message.get("name") or call.get("tool_name") or "tool")
            content = str(message.get("content") or "")
            target = call.get("target")
            status: Literal["succeeded", "failed"] = "failed" if self._failed(content) else "succeeded"
            summary, target, verified, bytes_written = self._summarize(tool_name, content, target)
            entries.append(
                MissionActivityEntry(
                    id=call_id or f"{path.stem}:{sequence}",
                    work_item_id=work_item_id,
                    work_item_label=work_item.label,
                    attempt=attempt,
                    sequence=sequence,
                    tool_name=tool_name,
                    status=status,
                    summary=summary,
                    target=target,
                    captured_at=message.get("timestamp") or call.get("captured_at"),
                    verified=verified and status == "succeeded",
                    bytes_written=bytes_written,
                )
            )
        return entries

    @staticmethod
    def _arguments(value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            return {}
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _target(self, tool_name: str, arguments: dict[str, Any]) -> str | None:
        if tool_name in {"web_fetch", "browser_open"}:
            value = arguments.get("url")
        elif tool_name == "web_search":
            value = arguments.get("query")
            if not isinstance(value, str) or not value.strip():
                return None
            return " ".join(value.split())[:240]
        elif tool_name in {"write_file", "read_file"}:
            value = arguments.get("path")
        else:
            return None
        return self._safe_target(value)

    def _safe_target(self, value: Any) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        target = value.strip()
        if target.startswith(("http://", "https://")):
            return target
        try:
            path = Path(target).expanduser().resolve()
        except OSError:
            return None
        try:
            path.relative_to(self.workspace.resolve())
        except ValueError:
            return None
        return f"~/.raven/workspace/{path.relative_to(self.workspace.resolve()).as_posix()}"

    @staticmethod
    def _failed(content: str) -> bool:
        lowered = content.lower()
        return "error:" in lowered or "invalid parameters" in lowered or "traceback" in lowered

    def _summarize(
        self,
        tool_name: str,
        content: str,
        target: str | None,
    ) -> tuple[str, str | None, bool, int | None]:
        if tool_name == "web_fetch":
            payload = self._embedded_json(content)
            status = payload.get("status") if payload else None
            final_url = self._safe_target(payload.get("finalUrl") if payload else None) or target
            length = payload.get("length") if payload else None
            if isinstance(status, int):
                suffix = f", {length} characters extracted" if isinstance(length, int) else ""
                return f"HTTP {status}{suffix}", final_url, 200 <= status < 400, None
        if tool_name == "web_search" and self._failed(content):
            return "Search provider was unavailable; the failure remained in the trace.", target, False, None
        if tool_name == "write_file":
            match = _WRITE_SUCCESS_RE.search(content)
            if match:
                bytes_written = int(match.group(1))
                written_target = self._safe_target(match.group(2).strip()) or target
                verified = self._verify_file(written_target, bytes_written)
                return f"Wrote {bytes_written} bytes to a local deliverable.", written_target, verified, bytes_written
            if self._failed(content):
                return "The first file write was rejected by tool validation.", target, False, None
        if self._failed(content):
            return "The tool returned an error that remained visible in the Worker record.", target, False, None
        return "The tool completed and its result remained in the Worker record.", target, True, None

    @staticmethod
    def _embedded_json(content: str) -> dict[str, Any]:
        start = content.find("{")
        if start < 0:
            return {}
        try:
            payload, _ = json.JSONDecoder().raw_decode(content[start:])
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def _verify_file(self, target: str | None, expected_size: int) -> bool:
        prefix = "~/.raven/workspace/"
        if target is None or not target.startswith(prefix):
            return False
        path = self.workspace / target.removeprefix(prefix)
        if not path.is_file():
            return False
        if path.stat().st_size == expected_size:
            return True
        try:
            return len(path.read_text(encoding="utf-8")) == expected_size
        except UnicodeDecodeError:
            return False


__all__ = ["GtmMissionActivityReader", "MissionActivityEntry"]
