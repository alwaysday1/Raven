"use client";

import { Check, Code2, Copy, Eye, FileCode2, PanelRightClose, X } from "lucide-react";
import { useMemo, useState } from "react";

import { MarkdownMessage } from "./MarkdownMessage";
import type { WorkspaceFileResult } from "@/lib/workspace";

interface FileWorkbenchProps {
  activePath?: string;
  files: WorkspaceFileResult[];
  onClose: (path: string) => void;
  onClosePanel: () => void;
  onSelect: (path: string) => void;
}

function fileName(path: string): string {
  return path.split("/").at(-1) ?? path;
}

function formatSize(content: string): string {
  const bytes = new TextEncoder().encode(content).byteLength;
  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`;
}

export function FileWorkbench({ activePath, files, onClose, onClosePanel, onSelect }: FileWorkbenchProps) {
  const [view, setView] = useState<"source" | "preview">("source");
  const [copied, setCopied] = useState(false);
  const file = files.find((candidate) => candidate.path === activePath);
  const extension = file?.path.split(".").at(-1)?.toLowerCase();
  const lines = useMemo(() => file?.content.split("\n") ?? [], [file?.content]);

  const copySource = async () => {
    if (!file) return;
    await navigator.clipboard.writeText(file.content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1200);
  };

  return (
    <aside className="file-workbench">
      <div className="file-tabs" role="tablist" aria-label="Open files">
        {files.map((candidate) => (
          <div className={`file-tab ${candidate.path === activePath ? "active" : ""}`} key={candidate.path}>
            <button onClick={() => onSelect(candidate.path)} role="tab" type="button">
              <FileCode2 size={13} /><span>{fileName(candidate.path)}</span>
            </button>
            <button aria-label={`Close ${fileName(candidate.path)}`} onClick={() => onClose(candidate.path)} type="button"><X size={12} /></button>
          </div>
        ))}
        <button className="close-workbench" aria-label="Close editor" onClick={onClosePanel} type="button"><PanelRightClose size={17} /></button>
      </div>
      {file ? (
        <>
          <div className="file-toolbar">
            <span title={file.path}>{file.path}</span>
            <small>{extension ?? "text"} · {lines.length} lines · {formatSize(file.content)}</small>
            <div className="view-switch" role="group" aria-label="File view">
              <button className={view === "source" ? "active" : ""} onClick={() => setView("source")} type="button"><Code2 size={13} /> Source</button>
              <button className={view === "preview" ? "active" : ""} onClick={() => setView("preview")} type="button"><Eye size={13} /> Preview</button>
            </div>
            <button className="copy-source" aria-label="Copy source" onClick={() => void copySource()} title="Copy source" type="button">{copied ? <Check size={14} /> : <Copy size={14} />}</button>
          </div>
          <div className="file-canvas">
            {view === "source" ? (
              <div className="source-code">
                {lines.map((line, index) => <div className="source-line" key={`${index}-${line}`}><span>{index + 1}</span><code>{line || " "}</code></div>)}
              </div>
            ) : extension === "html" || extension === "htm" ? (
              <iframe sandbox="" srcDoc={file.content} title={`Preview ${fileName(file.path)}`} />
            ) : extension === "md" || extension === "mdx" ? (
              <article className="file-markdown markdown"><MarkdownMessage>{file.content}</MarkdownMessage></article>
            ) : (
              <pre className="plain-preview">{file.content}</pre>
            )}
          </div>
        </>
      ) : (
        <div className="file-empty"><FileCode2 size={28} /><span>Select a file from Explorer</span></div>
      )}
    </aside>
  );
}
