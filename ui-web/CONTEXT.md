# Raven Web

The local browser front-end for Raven. It is a Next.js application that renders
Sessions, Turn Events, Runtime capabilities, and workspace previews without importing
Python Runtime internals.

## Language

**Web**:
The local browser front-end in `ui-web/`. The browser talks to same-origin Next.js API
routes; the Next.js server talks to the Runtime only over TUI-RPC. Not a Channel.

**Web Session**:
A Session whose key uses the `web:` Routing Tag. Web Sessions are stored by the shared
Runtime Session Manager and are isolated from TUI Sessions in the default session list.

**Inspector**:
The optional right-hand Web pane that shows read-only workspace file previews.

**System Dialog**:
The centered modal opened from the sidebar Models / Skills / Plugins buttons. Each
button opens one single-purpose dialog: model/provider configuration (switch model,
save or clear provider keys), the Skill Hub browser, or the Channel table.

**Mission Control**:
The `/gtm` Web surface for observing a Mission. It visualizes the current leader,
Mission Plan, Skill-backed Work Items, Skill Invocations, Artifacts, token and cost totals,
Judge verdicts, Evolution Proposals, and Host Handoffs. `/gtm/new` creates, compiles, and starts
a Raven-led Mission, while `/gtm/guide` provides bilingual operating instructions.
`/gtm/architecture` documents the current Skill-first Mission Runtime: objective compilation,
runtime Skill resolution, Artifact Contracts, Invocation traceability, the independent Judge,
and explicit Stage 1 boundaries. The architecture page also reads local screenshot evidence
through TUI-RPC so real Web states can be shown without committing binary assets. External Host
Agents can continue the same ledger through MCP.

**Mission Activity**:
The sanitized tool-outcome feed shown for a Mission. Web reads it through
`gtm.activity.list`; it never reads authoritative Work Item session records or Runtime paths
directly.

**Skill Hub**:
The evermind skill catalog at `skillhub.evermind.ai`. The Web browses it through the
same-origin `/api/skillhub` route, which proxies the public search endpoint. Installing
a skill goes through the `skill.install` TUI-RPC method: the Runtime downloads and
extracts the bundle into `<workspace>/skills/hub`, where the skill registry picks it up.

**Event Stream**:
The server-sent events connection from a Next.js route to the browser. It adapts one
TUI-RPC Subscription plus top-level interaction Notifications for one Web Session.
_Avoid_: calling it the Spine — it carries already-adapted Turn Events, not Runtime Deliverables.

## Boundaries

- Browser code calls only same-origin `/api/*` routes.
- Server routes use TUI-RPC for Session, Turn, and GTM Mission operations. The only external call is
  the read-only Skill Hub search proxy.
- GTM screenshot evidence is stored outside Git under the Runtime data directory. The Web receives
  its manifest and image bytes through `gtm.evidence.*` TUI-RPC methods rather than reading the
  Runtime filesystem directly.
- Workspace previews are read-only, restricted to the launch directory, and limited to
  text files no larger than 1 MiB. Secret and generated directories are excluded.
- The server binds to loopback only; Raven Web has no remote-access authentication model.
