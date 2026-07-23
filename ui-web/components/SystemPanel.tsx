"use client";

import { Box, Cable, Cpu, Puzzle, Sparkles, X } from "lucide-react";
import { useState } from "react";

import type { CliResult, ModelOptionsResult, SessionInfo } from "@/lib/rpc/types";

interface Overview {
  channels: CliResult;
  models: ModelOptionsResult;
  skills: CliResult;
  version: Record<string, unknown>;
}

interface SystemPanelProps {
  initialTab?: "models" | "skills" | "plugins";
  onClose: () => void;
  overview?: Overview;
  sessionInfo?: SessionInfo;
}

const ANSI_PATTERN = /\u001b\[[0-?]*[ -/]*[@-~]/g;

function cleanCli(value?: string): string {
  return (value ?? "").replace(ANSI_PATTERN, "").trim();
}

export function SystemPanel({ initialTab = "models", onClose, overview, sessionInfo }: SystemPanelProps) {
  const [tab, setTab] = useState(initialTab);
  const currentProvider = overview?.models.providers.find((provider) => provider.is_current);

  return (
    <aside className="system-panel">
      <header><span><Cpu size={15} /> System</span><button aria-label="Close system panel" onClick={onClose} type="button"><X size={15} /></button></header>
      <nav aria-label="System sections">
        <button className={tab === "models" ? "active" : ""} onClick={() => setTab("models")} type="button"><Box size={14} /> Models</button>
        <button className={tab === "skills" ? "active" : ""} onClick={() => setTab("skills")} type="button"><Sparkles size={14} /> Skills</button>
        <button className={tab === "plugins" ? "active" : ""} onClick={() => setTab("plugins")} type="button"><Puzzle size={14} /> Plugins</button>
      </nav>
      <div className="system-content">
        {tab === "models" && <>
          <div className="system-card"><small>Active provider</small><strong>{currentProvider?.name ?? sessionInfo?.provider ?? "Not configured"}</strong><span>{sessionInfo?.model ?? overview?.models.model ?? "No model"}</span></div>
          <div className="system-card"><small>Context usage</small><strong>{sessionInfo?.usage?.context_percent ?? 0}%</strong><span>{sessionInfo?.usage?.context_used ?? 0} / {sessionInfo?.usage?.context_max ?? sessionInfo?.context_window ?? 0} tokens</span></div>
          {overview?.models.providers.map((provider) => <div className="capability-row" key={provider.slug}><span><Cable size={13} /> {provider.name}</span><small>{provider.authenticated ? "connected" : "not connected"}</small></div>)}
        </>}
        {tab === "skills" && <pre>{cleanCli(overview?.skills.stdout) || "No skills reported."}</pre>}
        {tab === "plugins" && <pre>{cleanCli(overview?.channels.stdout) || "No channel plugins reported."}</pre>}
      </div>
    </aside>
  );
}
