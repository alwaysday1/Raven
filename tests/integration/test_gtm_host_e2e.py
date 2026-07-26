from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call(session: ClientSession, name: str, arguments: dict) -> dict:
    result = await session.call_tool(name, arguments)
    assert result.isError is not True
    assert isinstance(result.structuredContent, dict)
    return result.structuredContent


async def test_codex_to_claude_code_mission_handoff_over_real_mcp(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["RAVEN_GTM_STORE"] = str(tmp_path / "missions.json")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from raven.gtm.mcp_server import run_mcp_server; run_mcp_server()"],
        cwd=Path.cwd(),
        env=env,
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()
            assert initialized.serverInfo.name == "Raven GTM"
            assert len(tools.tools) >= 13

            mission = await call(
                session,
                "raven_gtm_create_mission",
                {
                    "title": "Promote Raven",
                    "objective": "Prove the digital organization survives its Codex session.",
                    "leader_platform": "codex",
                    "leader_label": "Codex",
                    "session_ref": "codex:mission-continuity",
                },
            )
            work_item = await call(
                session,
                "raven_gtm_add_work_item",
                {
                    "mission_id": mission["id"],
                    "role": "market_signal_scout",
                    "label": "Market Signal Scout",
                    "task": "Find the strongest durable-organization narrative.",
                    "model_tier": "fast",
                    "model": "host-native/fast",
                    "provider": "codex",
                },
            )
            work_item_id = work_item["work_items"][0]["id"]
            await call(
                session,
                "raven_gtm_start_work_item",
                {"mission_id": mission["id"], "work_item_id": work_item_id},
            )
            await call(
                session,
                "raven_gtm_complete_work_item",
                {
                    "mission_id": mission["id"],
                    "work_item_id": work_item_id,
                    "summary": "Durable organization is the strongest differentiated narrative.",
                    "input_tokens": 1200,
                    "output_tokens": 240,
                    "cost_usd": 0.02,
                },
            )
            artifact = await call(
                session,
                "raven_gtm_record_artifact",
                {
                    "mission_id": mission["id"],
                    "kind": "positioning_brief",
                    "title": "Durable Organization Positioning",
                    "summary": "Codex leads; Raven preserves and improves the organization.",
                    "content": "# Positioning\n\nThe organization survives the host session.",
                    "producer_worker_id": work_item_id,
                    "evidence": [work_item_id],
                },
            )
            evaluation = await call(
                session,
                "raven_gtm_record_evaluation",
                {
                    "mission_id": mission["id"],
                    "evaluator": "Independent GTM Judge",
                    "verdict": "improve",
                    "findings": ["The durable-organization narrative is clearer."],
                    "score_before": 0.55,
                    "score_after": 0.84,
                    "metrics": {"positioning_clarity": 0.9},
                },
            )
            evolution = await call(
                session,
                "raven_gtm_propose_evolution",
                {
                    "mission_id": mission["id"],
                    "capability": "market_positioning",
                    "from_version": "v1",
                    "to_version": "v2",
                    "hypothesis": "Lead with durable organizational continuity.",
                    "evidence": [artifact["artifacts"][0]["id"], evaluation["evaluations"][0]["id"]],
                },
            )
            evolution_id = evolution["evolutions"][0]["id"]
            await call(
                session,
                "raven_gtm_set_evolution_status",
                {
                    "mission_id": mission["id"],
                    "evolution_id": evolution_id,
                    "status": "validated",
                    "benchmark_delta": 0.29,
                },
            )
            await call(
                session,
                "raven_gtm_set_evolution_status",
                {
                    "mission_id": mission["id"],
                    "evolution_id": evolution_id,
                    "status": "promoted",
                    "benchmark_delta": 0.29,
                },
            )
            handed_off = await call(
                session,
                "raven_gtm_handoff",
                {
                    "mission_id": mission["id"],
                    "to_platform": "claude_code",
                    "to_label": "Claude Code",
                    "reason": "Resume the same durable organization in another host.",
                    "session_ref": "claude:mission-continuity",
                },
            )
            listed = await session.call_tool("raven_gtm_list_missions", {})

    assert listed.isError is not True
    assert handed_off["leader"]["platform"] == "claude_code"
    assert handed_off["capabilities"]["market_positioning"] == "v2"
    assert handed_off["usage"]["input_tokens"] == 1200
    assert handed_off["artifacts"][0]["kind"] == "positioning_brief"
    assert handed_off["evaluations"][0]["score_after"] == 0.84
