"use client";

import { Boxes, Check, Sparkles, Wrench, X } from "lucide-react";
import { useEffect } from "react";

import { ModelsPanel } from "./ModelsPanel";
import { SkillHubBrowser } from "./SkillHubBrowser";
import type { CliResult, ModelOptionsResult, SessionInfo } from "@/lib/rpc/types";

interface Overview {
  channels: CliResult;
  models: ModelOptionsResult;
  skills: CliResult;
  version: Record<string, unknown>;
}

export type SystemSection = "models" | "skills" | "plugins";

interface SystemModalProps {
  section: SystemSection;
  onClose: () => void;
  onModelChange?: (model: string) => void;
  overview?: Overview;
  sessionId?: string;
  sessionInfo?: SessionInfo;
}

const SECTIONS = {
  models: { icon: Boxes, title: "Models" },
  plugins: { icon: Wrench, title: "Plugins" },
  skills: { icon: Sparkles, title: "Skills" }
} as const;

const ANSI_PATTERN = /\u001b\[[0-?]*[ -/]*[@-~]/g;

function cleanCli(value?: string): string {
  return (value ?? "").replace(ANSI_PATTERN, "").trim();
}

interface CliTable {
  headers: string[];
  rows: string[][];
}

function parseCliTable(value?: string): CliTable | undefined {
  const lines = cleanCli(value).split("\n");
  const cells = (line: string) => line.split(/[┃│]/).slice(1, -1).map((cell) => cell.trim());
  const headerLine = lines.find((line) => line.trimStart().startsWith("┃"));
  if (!headerLine) return undefined;
  const headers = cells(headerLine);
  const rows = lines.filter((line) => line.trimStart().startsWith("│")).map(cells);
  if (!headers.length || !rows.length) return undefined;
  return { headers, rows };
}

function ChannelsTable({ stdout }: { stdout?: string }) {
  const table = parseCliTable(stdout);
  if (!table) return <pre>{cleanCli(stdout) || "No channel plugins reported."}</pre>;
  return (
    <table className="system-table">
      <thead>
        <tr>{table.headers.map((header) => <th key={header}>{header}</th>)}</tr>
      </thead>
      <tbody>
        {table.rows.map((row) => (
          <tr key={row[0]}>
            {row.map((cell, index) => (
              <td key={table.headers[index] ?? index}>
                {table.headers[index] === "Enabled"
                  ? cell ? <span className="cell-on"><Check size={13} /></span> : <span className="cell-off">–</span>
                  : cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function SystemModal({ section, onClose, onModelChange, overview, sessionId, sessionInfo }: SystemModalProps) {
  const { icon: Icon, title } = SECTIONS[section];

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onClick={(event) => { if (event.target === event.currentTarget) onClose(); }} role="presentation">
      <section aria-labelledby="system-modal-title" aria-modal="true" className={`system-modal ${section === "skills" ? "wide" : ""}`} role="dialog">
        <header><span id="system-modal-title"><Icon size={15} /> {title}</span><button aria-label={`Close ${title.toLowerCase()} dialog`} onClick={onClose} type="button"><X size={15} /></button></header>
        <div className="system-content">
          {section === "models" && <ModelsPanel initialOptions={overview?.models} onModelChange={onModelChange} sessionId={sessionId} sessionInfo={sessionInfo} />}
          {section === "skills" && <SkillHubBrowser />}
          {section === "plugins" && <ChannelsTable stdout={overview?.channels.stdout} />}
        </div>
      </section>
    </div>
  );
}
