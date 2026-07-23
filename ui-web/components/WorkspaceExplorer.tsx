"use client";

import { ChevronDown, ChevronRight, File, Folder, FolderOpen, RefreshCw } from "lucide-react";
import { useCallback, useState } from "react";

import type { WorkspaceDirectoryResult, WorkspaceEntry, WorkspaceResult } from "@/lib/workspace";

interface WorkspaceExplorerProps {
  initialDirectory: WorkspaceDirectoryResult;
  onOpenFile: (path: string) => void;
}

async function fetchWorkspace(path: string): Promise<WorkspaceResult> {
  const response = await fetch(`/api/workspace?path=${encodeURIComponent(path)}`);
  const payload = await response.json() as WorkspaceResult & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

export function WorkspaceExplorer({ initialDirectory, onOpenFile }: WorkspaceExplorerProps) {
  const [directories, setDirectories] = useState<Record<string, WorkspaceEntry[]>>(() => ({
    [initialDirectory.path]: initialDirectory.entries
  }));
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [loadingPath, setLoadingPath] = useState<string>();
  const [error, setError] = useState<string>();

  const refreshRoot = useCallback(async () => {
    setLoadingPath("");
    setError(undefined);
    try {
      const result = await fetchWorkspace("");
      if (result.kind === "directory") {
        setDirectories({ [result.path]: result.entries });
        setExpanded(new Set());
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setLoadingPath(undefined);
    }
  }, []);

  const toggleDirectory = useCallback(async (path: string) => {
    if (expanded.has(path)) {
      setExpanded((current) => {
        const next = new Set(current);
        next.delete(path);
        return next;
      });
      return;
    }

    setExpanded((current) => new Set(current).add(path));
    if (directories[path]) return;
    setLoadingPath(path);
    setError(undefined);
    try {
      const result = await fetchWorkspace(path);
      if (result.kind === "directory") {
        setDirectories((current) => ({ ...current, [path]: result.entries }));
      }
    } catch (requestError) {
      setExpanded((current) => {
        const next = new Set(current);
        next.delete(path);
        return next;
      });
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setLoadingPath(undefined);
    }
  }, [directories, expanded]);

  const renderEntries = (entries: WorkspaceEntry[], depth = 0) => entries.map((entry) => {
    const isDirectory = entry.kind === "directory";
    const isExpanded = expanded.has(entry.path);
    const children = directories[entry.path];
    return (
      <div key={entry.path}>
        <button
          className="explorer-row"
          onClick={() => isDirectory ? void toggleDirectory(entry.path) : onOpenFile(entry.path)}
          style={{ paddingLeft: `${8 + depth * 14}px` }}
          title={entry.path}
          type="button"
        >
          <span className="explorer-chevron">
            {isDirectory ? isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} /> : null}
          </span>
          {isDirectory ? isExpanded ? <FolderOpen size={14} /> : <Folder size={14} /> : <File size={14} />}
          <span>{entry.name}</span>
          {loadingPath === entry.path && <RefreshCw className="spin explorer-loading" size={11} />}
        </button>
        {isDirectory && isExpanded && children && renderEntries(children, depth + 1)}
      </div>
    );
  });

  return (
    <section className="explorer-pane">
      <header className="explorer-header">
        <span><ChevronDown size={13} /> Explorer</span>
        <button aria-label="Refresh files" onClick={() => void refreshRoot()} title="Refresh files" type="button">
          <RefreshCw className={loadingPath === "" ? "spin" : ""} size={14} />
        </button>
      </header>
      <div className="explorer-tree">
        {renderEntries(directories[initialDirectory.path] ?? initialDirectory.entries)}
        {error && <p className="explorer-error">{error}</p>}
      </div>
    </section>
  );
}
