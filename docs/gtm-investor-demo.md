# Raven GTM Investor Demo

## Product thesis

Codex and Claude Code remain the agents that understand the user and lead the work. Raven
gives those agents a durable digital organization: Missions, heterogeneous Worker Runs,
Artifacts, measured token and cost usage, independent Evaluation, governed capability
evolution, and cross-host leadership handoff.

Raven therefore competes with the organizational state that disappears when an agent
session ends, not with the host agent itself.

## Preflight

From the Raven checkout:

```bash
uv sync
npm ci --prefix ui-web
npm run build --prefix ui-web
uv run raven gtm host-config
```

Run the printed `codex mcp add` command once. Claude Code uses the checked-in `.mcp.json`
after the user approves the project MCP server. Both hosts then use the same Mission ledger
at `~/.raven/gtm/missions.json`.

Start the investor surface:

```bash
uv run raven web
```

Open `http://127.0.0.1:30142/gtm`. Mission Control refreshes the ledger automatically, so
MCP writes made by Codex or Claude Code appear without a manual browser refresh.

## Recording sequence

### 1. Codex creates the organization

In Codex, enter:

```text
Promote Raven. You remain the lead agent. Use Raven GTM to create a durable Mission, then
delegate a fast Market Signal Scout, a balanced Positioning Strategist, a premium Strategy
Advisor, a Campaign Operator, and an independent Growth Evaluator. Use native subagents to
do the work. Persist every Worker Run, Artifact, measured token/cost result, and evidence
link in Raven. Do not promote any capability until the independent evaluation is recorded.
```

Record Raven Web while the Mission and Worker team appear. Emphasize that Codex is still
the leader and Raven is the organizational control plane.

### 2. Show model routing and durable work

As Worker Runs finish, show:

- fast and balanced workers absorbing routine token volume;
- premium Advisor usage reserved for the high-judgment decision;
- Artifact lineage rather than raw chat transcripts;
- organization-level token and USD cost totals;
- the live Mission event ledger.

### 3. Evaluate and evolve

Ask Codex to record the independent Evaluation, propose an evidence-linked capability
version, validate it, and promote it. Raven enforces the transition from `proposed` to
`validated` before `promoted`, and writes the promoted version into the Mission capability
registry.

### 4. Claude Code takes over

Open Claude Code in the same checkout and enter:

```text
List Raven GTM Missions. Take over the active Promote Raven Mission from Codex. Read the
existing Worker Runs, Artifacts, usage, Evaluation, capability versions, and event history.
Hand leadership to Claude Code and continue from the existing organization without
recreating any prior work.
```

Show the leader changing from Codex to Claude Code while the Worker team, Artifacts, cost,
Evaluation, and promoted capability remain unchanged.

## Deterministic fallback

When network or model credentials are unsuitable for recording, use the same production
Mission ledger with the deterministic runner:

```bash
uv run raven gtm demo
```

Open Mission Control and select **Auto-run demo**. The seven stages exercise the same
storage, TUI-RPC, API, Web, Evaluation, capability promotion, and handoff paths as the
host-led flow; only the external model calls are replaced with deterministic results.

## Proof checklist

- Codex creates and leads the Mission through Raven MCP.
- Raven Web displays external MCP changes automatically.
- Worker model tiers, results, tokens, and cost are persisted.
- Advisor and independent Evaluator are visibly separate roles.
- Artifact evidence survives outside the host conversation.
- Capability promotion requires evidence and a validated state.
- Claude Code discovers and takes over the same Mission.
- The promoted capability and complete organizational ledger survive the handoff.
