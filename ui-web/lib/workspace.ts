import { realpath, readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";

const MAX_TEXT_BYTES = 1024 * 1024;
const HIDDEN_NAMES = new Set([
  ".git",
  ".next",
  ".pytest_cache",
  ".raven",
  ".ruff_cache",
  ".venv",
  "__pycache__",
  "key.env",
  "node_modules"
]);

export interface WorkspaceEntry {
  kind: "directory" | "file";
  name: string;
  path: string;
}

export interface WorkspaceDirectoryResult {
  kind: "directory";
  path: string;
  root: string;
  entries: WorkspaceEntry[];
}

export interface WorkspaceFileResult {
  kind: "file";
  path: string;
  root: string;
  content: string;
}

export type WorkspaceResult = WorkspaceDirectoryResult | WorkspaceFileResult;

export function workspaceRoot(): string {
  return path.resolve(/* turbopackIgnore: true */ process.env.RAVEN_WEB_WORKSPACE ?? process.cwd());
}

async function resolveAllowedPath(relativePath: string): Promise<string> {
  const root = await realpath(workspaceRoot());
  const candidate = await realpath(path.resolve(/* turbopackIgnore: true */ root, relativePath || "."));
  if (candidate !== root && !candidate.startsWith(`${root}${path.sep}`)) {
    throw new Error("Path is outside the Raven Web workspace");
  }
  const parts = path.relative(root, candidate).split(path.sep);
  if (parts.some((part) => HIDDEN_NAMES.has(part) || part === ".env" || part.startsWith(".env."))) {
    throw new Error("Sensitive workspace paths cannot be previewed");
  }
  return candidate;
}

export async function readWorkspacePath(relativePath: string): Promise<WorkspaceResult> {
  const root = await realpath(workspaceRoot());
  const absolute = await resolveAllowedPath(relativePath);
  const info = await stat(absolute);
  const normalized = path.relative(root, absolute);

  if (info.isDirectory()) {
    const children = await readdir(absolute, { withFileTypes: true });
    const entries: WorkspaceEntry[] = children
      .filter((entry) => !HIDDEN_NAMES.has(entry.name) && entry.name !== ".env" && !entry.name.startsWith(".env."))
      .map<WorkspaceEntry>((entry) => ({
        kind: entry.isDirectory() ? "directory" : "file",
        name: entry.name,
        path: path.join(normalized, entry.name)
      }))
      .sort((left, right) => {
        if (left.kind !== right.kind) {
          return left.kind === "directory" ? -1 : 1;
        }
        return left.name.localeCompare(right.name);
      });
    return { kind: "directory" as const, path: normalized, entries, root };
  }

  if (!info.isFile()) {
    throw new Error("Unsupported workspace entry");
  }
  if (info.size > MAX_TEXT_BYTES) {
    throw new Error("File is larger than the 1 MiB preview limit");
  }
  const content = await readFile(absolute, "utf8");
  if (content.includes("\0")) {
    throw new Error("Binary files cannot be previewed as text");
  }
  return { kind: "file" as const, path: normalized, content, root };
}
