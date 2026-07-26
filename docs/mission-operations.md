# Raven Mission Operations Guide

## Operating model

Raven can create, lead, execute, evaluate, and preserve a Mission without Codex or Claude
Code. External host agents remain optional high-intelligence leaders that can create or take
over the same durable organization through Raven MCP.

Every Mission preserves its Worker Runs, Artifacts, token and cost usage, Evaluations,
Evolution Proposals, capability versions, events, and leadership handoffs.

## Run from Raven Web

From the Raven checkout:

```bash
uv sync
npm ci --prefix ui-web
uv run raven web
```

Open `http://127.0.0.1:30142/gtm`, then:

1. Select **New Mission**.
2. Enter a title and objective.
3. Choose Go to market, AI for Science, or General research.
4. Select **Create and start**.
5. Watch each Worker move from queued to running to completed.
6. Open any Artifact to review the complete deliverable.
7. Verify the Evaluation and promoted capability use recorded evidence.

Raven uses the model configured in Raven Web. If AgentLoop is unavailable, configure a
provider and model from the main Raven Web Models panel, then start the Mission again.

## Run from a shell

A Mission that already has a compiled plan can be executed without Raven Web:

```bash
uv run raven gtm run <mission-id>
```

The command builds the same AgentLoop Raven Web uses, executes every Plan Node, runs the
independent judge, and prints the final status with the Artifact count, tokens, and cost. A
Mission with no compiled plan is reported rather than executed; compile one from Raven Web or
with the `raven_mission_compile` MCP tool first.

## Continue from Codex or Claude Code

Generate the local MCP configuration:

```bash
uv run raven gtm host-config
```

Codex can use the printed `codex mcp add` command. Claude Code can use the checked-in
`.mcp.json` after project approval. Both hosts read and write the same Mission ledger at
`~/.raven/gtm/missions.json`.

An external host should first list Missions, read the selected Mission, then record a Host
Handoff before directing more work. The Worker Runs, Artifacts, cost, Evaluation, capability
versions, and event history remain unchanged.

## Evidence checklist

- Raven Web can create and execute a Mission without an external host agent.
- Worker status, model, results, tokens, and cost are persisted.
- Artifacts expose complete deliverable content and evidence references.
- Evaluation is recorded separately from Worker production.
- Capability promotion requires evidence and a validated transition.
- Codex or Claude Code can take over the same Mission without recreating prior work.
