from __future__ import annotations

import json
from pathlib import Path

from raven.gtm.activity import GtmMissionActivityReader
from raven.gtm.models import GtmMission, HostIdentity, WorkItem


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
            )
        ],
    )


def test_activity_reader_projects_tool_results_and_verifies_files(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    sessions = workspace / "sessions" / "mission"
    sessions.mkdir(parents=True)
    output = workspace / "deliverables" / "report.md"
    output.parent.mkdir()
    output.write_text("proof", encoding="utf-8")
    session = sessions / "mission_activity123_worker_worker_research123_attempt_2.jsonl"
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
