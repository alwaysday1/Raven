# Raven Skill-first Mission Operations Guide

## Operating model

Raven stores GTM methodology in six first-party `SKILL.md` files. A Mission objective is compiled
into a Mission Plan instead of creating a fixed team: positioning objectives use four Plan Nodes,
content or SEO objectives use five, and a full launch uses six.

Every Plan Node becomes one Work Item. At execution time Raven resolves the selected Skill,
records its version and content digest in a Skill Invocation, validates the resulting Artifact
against an Artifact Contract, and preserves the tools actually called, token usage, and cost. An
independent Judge receives the objective, contracts, Artifacts, Evidence, deterministic validation
results, time, and cost; it does not receive the production Agent's reasoning.

## Plan selection

Four nodes always run: `market_signals`, `positioning`, `strategy_review`, and `evaluation`.
The objective adds optional nodes using the Recipe trigger terms:

| Optional node | Objective trigger terms |
| --- | --- |
| `content` | `content`, `seo`, `geo`, `blog`, `内容`, `文章` |
| `campaign` | `launch`, `campaign`, `14`, `outbound`, `pr`, `推广`, `发布`, `计划` |

Use an explicit objective when all six nodes are required. For example:

```text
Launch Raven with an evidence-based 14-day campaign covering content, SEO, PR, and outbound.
```

## Run from Raven Web

From the Raven checkout:

```bash
uv sync
npm ci --prefix ui-web
uv run raven web
```

Open `http://127.0.0.1:30142/gtm`, then:

1. Select **New Mission**.
2. Enter the Mission title and objective. Those are the only user inputs.
3. Select **Create and start** to create the Mission, compile its plan, and start execution.
4. Confirm that the displayed Plan Nodes match the objective.
5. Inspect each Work Item's resolved Skill, host, model, actual tools, Artifact Contract, attempts,
   tokens, and cost.
6. Open each Artifact to review the complete deliverable and Evidence references.
7. Read the independent Judge verdict: `pass`, `improve`, or `fail`.

Raven uses the model configured in Raven Web. If AgentLoop is unavailable, configure a provider and
model from the main Raven Web Models panel, then start the Mission again.

## Run from a shell

A Mission that already has a compiled plan can be executed without Raven Web:

```bash
uv run raven gtm run <mission-id>
```

The command builds the same AgentLoop Raven Web uses, executes every Plan Node, runs the independent
Judge, and prints the final status with the Artifact count, tokens, and cost. A Mission with no
compiled plan is reported rather than executed; compile one from Raven Web or with the
`raven_mission_compile` MCP tool first.

## Continue from Codex or Claude Code

Generate the local MCP configuration:

```bash
uv run raven gtm host-config
```

Codex can use the printed `codex mcp add` command. Claude Code can use the checked-in `.mcp.json`
after project approval. Both hosts read and write the same Mission ledger at
`~/.raven/gtm/missions.json`.

An external Host Agent should first list Missions, read the selected Mission, then record a Host
Handoff before directing more work. The Mission Plan, Work Items, Skill Invocations, Artifacts,
cost, Judge verdict, capability candidates, and event history remain unchanged.

## Current Stage 1 boundaries

- Plan Nodes execute serially in topological order; the DAG does not yet run nodes in parallel.
- `max_cost_usd` is carried and displayed but does not stop execution or enforce approval.
- No community Skill is pinned by default because the Skill Hub endpoint is not configured.
- `paused` is a persisted status, but no Web, CLI, or MCP control currently sets it.
- Raven Web has TypeScript and build checks but no component-test harness.
- A concurrent Turn may be offered a mission-scoped tool definition; an unauthorized call is
  rejected and records no Evidence.
- A Judge verdict does not automatically create, validate, or promote a Skill version.

## Evidence checklist

- The Mission Plan contains the nodes required by the objective and no optional nodes it did not
  request.
- Every Work Item resolves a versioned Skill and records a content digest.
- Each Artifact satisfies its declared Artifact Contract or records the failed validation and
  bounded repair attempt.
- Skill Invocations preserve the tools actually called, token usage, cost, and produced Artifacts.
- The Judge verdict is recorded separately from production and cannot pass with a required
  deliverable missing.
- Codex or Claude Code can take over the same Mission without recreating prior work.
