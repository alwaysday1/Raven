# Raven Web

Raven Web is the local browser front-end for Raven. It keeps the Python Runtime as the
single owner of Sessions, the Agent Loop, Spine, tools, Skills, providers, and Channels.
Next.js API routes adapt that Runtime over the existing authenticated TUI-RPC connection.

## Run from source

```bash
npm ci --prefix ui-web
uv run raven web
```

The command binds to `127.0.0.1:30142`, opens a browser, and treats the directory where
you invoked it as the read-only preview workspace. Use `--no-open`, `--port`, or `--dev`
when needed. Raven Web intentionally rejects non-loopback hostnames.

## Checks

```bash
npm run type-check --prefix ui-web
npm run lint --prefix ui-web
npm run build --prefix ui-web
uv run raven web --check
```

## Boundaries

- The browser never receives the TUI-RPC token and never opens the Runtime socket.
- Session and Turn mutations go through same-origin API routes.
- The workspace browser is read-only, root-contained, excludes secret/generated paths,
  and limits text previews to 1 MiB.
- Generated `.next/` output and `node_modules/` stay outside git.
