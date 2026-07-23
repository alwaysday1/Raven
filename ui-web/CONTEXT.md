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
The optional right-hand Web pane that shows Runtime model/provider state, Channel and
Skill command output, and read-only workspace file previews.

**Event Stream**:
The server-sent events connection from a Next.js route to the browser. It adapts one
TUI-RPC Subscription plus top-level interaction Notifications for one Web Session.
_Avoid_: calling it the Spine — it carries already-adapted Turn Events, not Runtime Deliverables.

## Boundaries

- Browser code calls only same-origin `/api/*` routes.
- Server routes use TUI-RPC for Session and Turn operations.
- Workspace previews are read-only, restricted to the launch directory, and limited to
  text files no larger than 1 MiB. Secret and generated directories are excluded.
- The server binds to loopback only; Raven Web has no remote-access authentication model.
