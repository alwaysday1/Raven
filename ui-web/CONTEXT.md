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
The `/gtm` Web surface for observing and advancing a GTM Mission. It visualizes the Host
Agent, heterogeneous Worker Runs, Artifact graph, token and cost totals, Evaluation results,
Evolution Proposals, and Host Handoffs. All reads and writes go through `gtm.*` TUI-RPC
methods and the shared Runtime Mission ledger.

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
- Workspace previews are read-only, restricted to the launch directory, and limited to
  text files no larger than 1 MiB. Secret and generated directories are excluded.
- The server binds to loopback only; Raven Web has no remote-access authentication model.
