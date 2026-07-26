from __future__ import annotations

import json
from pathlib import Path

from raven.gtm.activity import GtmMissionActivityReader
from raven.gtm.models import GtmMission, HostIdentity, WorkItem
from raven.gtm.runner import RavenMissionRunner
from raven.session.manager import SessionManager
from tests.test_gtm_runner import _AgentLoop, _fresh, _planned, _resolver

_EVIDENCE_URL = "https://example.test/evidence"


def _mission() -> GtmMission:
    return GtmMission(
        id="mission_activity123",
        title="Promote Raven",
        objective="Produce a verified launch plan.",
        brand="Raven",
        leader=HostIdentity(platform="raven", label="Raven"),
        work_items=[
            WorkItem(
                id="worker_research123",
                role="researcher",
                label="Researcher",
                task="Collect evidence.",
                model_tier="balanced",
                model="test-model",
                provider="test-provider",
                plan_node_id="market_signals",
                attempt=2,
            )
        ],
    )


class _SessionWritingAgentLoop(_AgentLoop):
    """Writes its tool trace where the real AgentLoop does: through SessionManager
    keyed by ``req.conversation``, so the filename comes from the runner's own
    conversation key instead of a literal."""

    def __init__(self, workspace: Path) -> None:
        self.sessions = SessionManager(workspace)
        self.calls = 0
        self.failed_once = False

    async def run_turn(self, req, emit, drain, **kwargs):
        if req.source.sender_id == "market_signals":
            self._write_tool_trace(req.conversation)
            if not self.failed_once:
                self.failed_once = True
                kwargs["text_sink"]["text"] = ""
                return
        await super().run_turn(req, emit, drain, **kwargs)

    def _write_tool_trace(self, conversation: str) -> None:
        self.calls += 1
        call_id = f"fetch-{self.calls}"
        session = self.sessions.get_or_create(conversation)
        session.record(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": call_id,
                        "function": {"name": "web_fetch", "arguments": json.dumps({"url": _EVIDENCE_URL})},
                    }
                ],
            }
        )
        session.record(
            {
                "role": "tool",
                "tool_call_id": call_id,
                "name": "web_fetch",
                "content": json.dumps({"status": 200, "finalUrl": _EVIDENCE_URL, "length": 120}),
            }
        )
        self.sessions.save(session)


async def test_activity_reader_maps_runner_written_sessions_to_work_items(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    service, mission_id = _planned(tmp_path)
    loop = _fresh(_SessionWritingAgentLoop(workspace))
    runner = RavenMissionRunner(service, loop, resolver=_resolver(tmp_path))

    await runner.run(mission_id)
    service.prepare_mission_retry(mission_id)
    await runner.run(mission_id)

    mission = service.get_mission(mission_id)
    item = next(entry for entry in mission.work_items if entry.plan_node_id == "market_signals")
    activity = GtmMissionActivityReader(workspace).list(mission)

    assert mission.status == "completed"
    assert item.attempt == 1
    assert [entry.tool_name for entry in activity] == ["web_fetch", "web_fetch"]
    assert {entry.work_item_id for entry in activity} == {item.id}
    assert {entry.work_item_label for entry in activity} == {item.label}
    assert [entry.attempt for entry in activity] == [item.attempt, item.attempt]
    assert len({entry.id for entry in activity}) == 2
    assert {entry.target for entry in activity} == {_EVIDENCE_URL}
    assert {entry.summary for entry in activity} == {"HTTP 200, 120 characters extracted"}


def test_activity_reader_projects_tool_results_and_verifies_files(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    sessions = workspace / "sessions" / "mission"
    sessions.mkdir(parents=True)
    output = workspace / "deliverables" / "report.md"
    output.parent.mkdir()
    output.write_text("proof", encoding="utf-8")
    session = sessions / "mission_activity123_node_market_signals_invocation_skillrun_abc123.jsonl"
    session.write_text(
        "\n".join(
            json.dumps(item)
            for item in [
                {
                    "role": "assistant",
                    "timestamp": "2026-07-25T12:00:00",
                    "tool_calls": [
                        {
                            "id": "fetch-1",
                            "function": {"name": "web_fetch", "arguments": json.dumps({"url": "https://example.com"})},
                        },
                        {
                            "id": "search-1",
                            "function": {"name": "web_search", "arguments": json.dumps({"query": "raven agent"})},
                        },
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": "fetch-1",
                    "name": "web_fetch",
                    "content": '[BEGIN]\n{"status": 200, "finalUrl": "https://example.com", "length": 320}\n[END]',
                },
                {
                    "role": "tool",
                    "tool_call_id": "search-1",
                    "name": "web_search",
                    "content": "Error: search key is not configured",
                },
                {
                    "role": "assistant",
                    "timestamp": "2026-07-25T12:01:00",
                    "tool_calls": [
                        {
                            "id": "write-1",
                            "function": {"name": "write_file", "arguments": json.dumps({"path": str(output)})},
                        }
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": "write-1",
                    "name": "write_file",
                    "content": f"Successfully wrote 5 bytes to {output}",
                },
            ]
        ),
        encoding="utf-8",
    )

    activity = GtmMissionActivityReader(workspace).list(_mission())

    assert [(item.tool_name, item.status) for item in activity] == [
        ("web_fetch", "succeeded"),
        ("web_search", "failed"),
        ("write_file", "succeeded"),
    ]
    assert activity[0].summary == "HTTP 200, 320 characters extracted"
    assert activity[0].verified is True
    assert activity[1].target == "raven agent"
    assert activity[2].target == "~/.raven/workspace/deliverables/report.md"
    assert activity[2].bytes_written == 5
    assert activity[2].verified is True
    assert activity[2].attempt == 2


def test_activity_reader_does_not_expose_files_outside_workspace(tmp_path: Path) -> None:
    reader = GtmMissionActivityReader(tmp_path / "workspace")

    assert reader._safe_target("/tmp/private.txt") is None
