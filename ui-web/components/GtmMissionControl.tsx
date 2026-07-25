"use client";

import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Bot,
  BrainCircuit,
  Check,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Cpu,
  FileStack,
  Gauge,
  GitBranch,
  Layers3,
  LoaderCircle,
  Network,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Route,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  UsersRound,
  Zap
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import type {
  GtmArtifact,
  GtmMission,
  GtmMissionEvent,
  GtmWorkerRun
} from "@/lib/rpc/types";

const STAGES = [
  "Team assembled",
  "Research live",
  "Positioning ready",
  "Advisor decision",
  "Campaign delivered",
  "Evaluation complete",
  "Capability promoted",
  "Claude Code handoff"
];

async function jsonRequest<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  const payload = await response.json() as T & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

function wait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

function fetchMissions(): Promise<{ missions: GtmMission[] }> {
  return jsonRequest<{ missions: GtmMission[] }>("/api/gtm/missions", { cache: "no-store" });
}

function formatTokens(value: number): string {
  return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

function formatTime(value: string): string {
  return new Intl.DateTimeFormat("en", { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(value));
}

function titleCase(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function workerProgress(worker: GtmWorkerRun): number {
  if (worker.status === "completed") return 100;
  if (worker.status === "running") return 62;
  if (worker.status === "failed" || worker.status === "cancelled") return 100;
  return 12;
}

function missionStage(mission: GtmMission): number {
  if (mission.metadata.demo === true) return Number(mission.metadata.demo_stage ?? 0);
  if (mission.handoffs.length) return 7;
  if (mission.evolutions.some((evolution) => evolution.status === "promoted")) return 6;
  if (mission.evaluations.length) return 5;
  if (mission.artifacts.some((artifact) => artifact.kind === "campaign_kit")) return 4;
  if (mission.workers.some((worker) => worker.model_tier === "premium" && worker.status === "completed")) return 3;
  if (mission.artifacts.length) return 2;
  if (mission.workers.some((worker) => worker.status === "running" || worker.status === "completed")) return 1;
  return 0;
}

function WorkerCard({ worker }: { worker: GtmWorkerRun }) {
  return <article className={`gtm-worker gtm-status-${worker.status}`}>
    <header>
      <span className="gtm-worker-icon"><Bot size={18} /></span>
      <span><strong>{worker.label}</strong><small>{titleCase(worker.role)}</small></span>
      <span className={`gtm-tier gtm-tier-${worker.model_tier}`}>{worker.model_tier}</span>
    </header>
    <p>{worker.summary ?? worker.task}</p>
    <div className="gtm-progress"><span style={{ width: `${workerProgress(worker)}%` }} /></div>
    <footer>
      <span><Cpu size={13} /> {worker.model}</span>
      <span>{worker.status === "completed" ? <Check size={13} /> : worker.status === "running" ? <Activity size={13} /> : <Clock3 size={13} />} {worker.status}</span>
      <span>{formatTokens(worker.usage.input_tokens + worker.usage.output_tokens)} tok</span>
    </footer>
  </article>;
}

function ArtifactCard({ artifact, workers }: { artifact: GtmArtifact; workers: GtmWorkerRun[] }) {
  const producer = workers.find((worker) => worker.id === artifact.producer_worker_id);
  return <article className="gtm-artifact">
    <div className="gtm-artifact-kind"><FileStack size={15} /> {titleCase(artifact.kind)}</div>
    <h3>{artifact.title}</h3>
    <p>{artifact.summary}</p>
    <footer>
      <span>{producer?.label ?? "Mission lead"}</span>
      <span>{artifact.evidence.length} evidence link{artifact.evidence.length === 1 ? "" : "s"}</span>
    </footer>
  </article>;
}

function EventRow({ event, last }: { event: GtmMissionEvent; last: boolean }) {
  return <li className={last ? "latest" : ""}>
    <span className="gtm-event-node">{event.type.includes("completed") || event.type.includes("promoted") ? <Check size={12} /> : <ChevronRight size={12} />}</span>
    <div><strong>{event.message}</strong><small>{event.actor} · {formatTime(event.at)}</small></div>
  </li>;
}

export function GtmMissionControl() {
  const [missions, setMissions] = useState<GtmMission[]>([]);
  const [selected, setSelected] = useState<GtmMission>();
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [autoRunning, setAutoRunning] = useState(false);
  const [error, setError] = useState<string>();

  const loadMissions = useCallback(async () => {
    setError(undefined);
    try {
      const result = await fetchMissions();
      setMissions(result.missions);
      setSelected((current) => result.missions.find((mission) => mission.id === current?.id) ?? result.missions[0]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void fetchMissions()
      .then((result) => {
        if (!active) return;
        setMissions(result.missions);
        setSelected(result.missions[0]);
      })
      .catch((requestError: unknown) => {
        if (active) setError(requestError instanceof Error ? requestError.message : String(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const interval = window.setInterval(() => {
      void fetchMissions().then((result) => {
        setMissions(result.missions);
        setSelected((current) => result.missions.find((mission) => mission.id === current?.id) ?? result.missions[0]);
      }).catch(() => undefined);
    }, 1200);
    return () => window.clearInterval(interval);
  }, []);

  const createMission = async () => {
    setWorking(true);
    setError(undefined);
    try {
      const result = await jsonRequest<{ mission: GtmMission }>("/api/gtm/missions", { method: "POST" });
      setSelected(result.mission);
      setMissions((current) => [result.mission, ...current]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setWorking(false);
    }
  };

  const advanceMission = async (mission: GtmMission, steps = 1): Promise<GtmMission> => {
    const result = await jsonRequest<{ mission: GtmMission }>(`/api/gtm/missions/${encodeURIComponent(mission.id)}/advance`, {
      body: JSON.stringify({ steps }),
      headers: { "Content-Type": "application/json" },
      method: "POST"
    });
    setSelected(result.mission);
    setMissions((current) => current.map((item) => item.id === result.mission.id ? result.mission : item));
    return result.mission;
  };

  const runNextStage = async () => {
    if (!selected) return;
    setWorking(true);
    setError(undefined);
    try {
      await advanceMission(selected);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setWorking(false);
    }
  };

  const runAutomatically = async () => {
    if (!selected) return;
    setAutoRunning(true);
    setWorking(true);
    setError(undefined);
    try {
      let mission = selected;
      while (Number(mission.metadata.demo_stage ?? 0) < 7) {
        mission = await advanceMission(mission);
        await wait(850);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setAutoRunning(false);
      setWorking(false);
    }
  };

  const stage = selected ? missionStage(selected) : 0;
  const isDeterministicDemo = selected?.metadata.demo === true;
  const completedWorkers = selected?.workers.filter((worker) => worker.status === "completed").length ?? 0;
  const totalTokens = selected ? selected.usage.input_tokens + selected.usage.output_tokens : 0;
  const routedTokens = selected?.workers
    .filter((worker) => worker.model_tier === "fast" || worker.model_tier === "balanced")
    .reduce((total, worker) => total + worker.usage.input_tokens + worker.usage.output_tokens, 0) ?? 0;
  const routedPercent = totalTokens ? Math.round((routedTokens / totalTokens) * 100) : 0;
  const evaluation = selected?.evaluations.at(-1);
  const evolution = selected?.evolutions.at(-1);
  const recentEvents = useMemo(() => selected?.events.slice(-10).reverse() ?? [], [selected]);

  return <main className="gtm-shell">
    <header className="gtm-topbar">
      <Link className="gtm-brand" href="/"><span><Sparkles size={16} /></span> Raven <small>Mission Control</small></Link>
      <nav>
        <span className="gtm-live"><i /> Organization online</span>
        <button onClick={() => void loadMissions()} type="button"><RefreshCw size={15} /> Sync ledger</button>
        <Link href="/"><ArrowLeft size={15} /> Raven Web</Link>
      </nav>
    </header>

    <div className="gtm-layout">
      <aside className="gtm-mission-rail">
        <div className="gtm-rail-heading"><span>MISSIONS</span><button aria-label="Create investor mission" disabled={working} onClick={() => void createMission()}><Plus size={15} /></button></div>
        {missions.map((mission) => <button className={mission.id === selected?.id ? "active" : ""} key={mission.id} onClick={() => setSelected(mission)}>
          <span className="gtm-mission-mark"><Target size={15} /></span>
          <span><strong>{mission.title}</strong><small>{mission.leader.label} · stage {missionStage(mission)}/7</small></span>
          <i className={`gtm-mission-state ${mission.status}`} />
        </button>)}
        {!loading && missions.length === 0 && <div className="gtm-rail-empty"><Network size={24} /><p>No durable organization yet.</p></div>}
        <div className="gtm-rail-principle"><ShieldCheck size={16} /><p><strong>Raven persists the organization.</strong> Codex and Claude Code remain the leaders.</p></div>
      </aside>

      <section className="gtm-main">
        {loading ? <div className="gtm-loading"><LoaderCircle className="spin" size={28} /> Opening mission ledger…</div>
          : !selected ? <div className="gtm-welcome">
            <span><Network size={30} /></span><p>Investor demo</p><h1>Turn Codex into a persistent digital organization.</h1>
            <button disabled={working} onClick={() => void createMission()}><Plus size={17} /> Create “Promote Raven” Mission</button>
          </div>
            : <>
              <section className="gtm-hero">
                <div className="gtm-kicker"><span>INVESTOR DEMO</span><i /> LIVE MISSION LEDGER</div>
                <div className="gtm-hero-grid">
                  <div>
                    <h1>Codex leads.<br /><em>Raven makes the organization last.</em></h1>
                    <p>{selected.objective}</p>
                  </div>
                  <div className="gtm-prompt-card">
                    <span><GitBranch size={14} /> USER PROMPT IN CODEX</span>
                    <blockquote>“Promote Raven. Build the market strategy, execute it with the right team, evaluate the result, and improve the organization.”</blockquote>
                    <footer><span>Mission {selected.id.slice(-8)}</span><strong>{selected.status}</strong></footer>
                  </div>
                </div>
                <div className="gtm-stage-track">
                  {STAGES.map((label, index) => <div className={index < stage ? "complete" : index === stage ? "active" : ""} key={label}>
                    <span>{index < stage ? <Check size={12} /> : index + 1}</span><small>{label}</small>
                  </div>)}
                </div>
                <div className="gtm-demo-controls">
                  {isDeterministicDemo ? <>
                    <button className="primary" disabled={working || stage >= 7} onClick={() => void runNextStage()}>{working && !autoRunning ? <LoaderCircle className="spin" size={16} /> : <Play size={16} />} Run next stage</button>
                    <button disabled={working || stage >= 7} onClick={() => void runAutomatically()}>{autoRunning ? <Pause size={16} /> : <Zap size={16} />} {autoRunning ? "Running organization…" : "Auto-run demo"}</button>
                    <span>{stage >= 7 ? "Handoff complete — open this Mission from Claude Code." : `Next: ${STAGES[Math.min(stage + 1, 7)]}`}</span>
                  </> : <span className="gtm-host-live"><Activity size={14} /> Host-led Mission · Raven Web is following the shared ledger live</span>}
                </div>
              </section>

              {error && <div className="gtm-error">{error}</div>}

              <section className="gtm-metrics">
                <article><span><UsersRound size={17} /> WORKERS</span><strong>{completedWorkers}<small> / {selected.workers.length}</small></strong><p>heterogeneous specialists completed</p></article>
                <article><span><FileStack size={17} /> ARTIFACTS</span><strong>{selected.artifacts.length}</strong><p>durable, evidence-linked outputs</p></article>
                <article><span><Gauge size={17} /> TOKENS</span><strong>{formatTokens(totalTokens)}</strong><p>visible across every worker</p></article>
                <article><span><Zap size={17} /> ROUTED OFF PREMIUM</span><strong>{routedPercent}%</strong><p>handled by fast and balanced workers</p></article>
                <article><span><CircleDollarSign size={17} /> COST</span><strong>${selected.usage.cost_usd.toFixed(2)}</strong><p>organization-level spend</p></article>
              </section>

              <section className="gtm-panel gtm-continuity">
                <header><div><span className="gtm-section-kicker">HOST-LED ARCHITECTURE</span><h2>One Mission. Multiple leaders. Zero organizational amnesia.</h2></div><Route size={24} /></header>
                <div className="gtm-host-flow">
                  <article className={selected.handoffs.length === 0 ? "active" : "complete"}><span className="gtm-host-logo codex">C</span><div><small>CREATED + LED BY</small><strong>Codex</strong><p>Understands the goal and dispatches native subagents.</p></div></article>
                  <span className="gtm-flow-arrow"><ArrowRight size={20} /></span>
                  <article className="raven active"><span className="gtm-host-logo raven"><Network size={22} /></span><div><small>PERSISTED BY</small><strong>Raven</strong><p>Mission, team, artifacts, spend, evaluation, and evolution.</p></div></article>
                  <span className="gtm-flow-arrow"><ArrowRight size={20} /></span>
                  <article className={selected.leader.platform === "claude_code" ? "active" : "pending"}><span className="gtm-host-logo claude">A</span><div><small>RESUMED BY</small><strong>Claude Code</strong><p>{selected.handoffs.at(-1)?.reason ?? "Ready to inherit the full organization."}</p></div></article>
                </div>
              </section>

              <div className="gtm-two-column">
                <section className="gtm-panel">
                  <header><div><span className="gtm-section-kicker">DIGITAL TEAM</span><h2>Right model for every decision</h2></div><Cpu size={22} /></header>
                  <div className="gtm-worker-grid">{selected.workers.map((worker) => <WorkerCard key={worker.id} worker={worker} />)}</div>
                </section>
                <section className="gtm-panel gtm-timeline">
                  <header><div><span className="gtm-section-kicker">LIVE LEDGER</span><h2>Organization activity</h2></div><Activity size={22} /></header>
                  <ol>{recentEvents.map((event, index) => <EventRow event={event} key={event.id} last={index === 0} />)}</ol>
                </section>
              </div>

              <section className="gtm-panel">
                <header><div><span className="gtm-section-kicker">SHARED ARTIFACT GRAPH</span><h2>Work survives the chat window</h2></div><Layers3 size={22} /></header>
                {selected.artifacts.length ? <div className="gtm-artifact-grid">{selected.artifacts.map((artifact) => <ArtifactCard artifact={artifact} key={artifact.id} workers={selected.workers} />)}</div>
                  : <div className="gtm-empty-panel"><FileStack size={22} /> Run research to create durable, evidence-linked artifacts.</div>}
              </section>

              <div className="gtm-two-column gtm-outcomes">
                <section className="gtm-panel gtm-evaluation">
                  <header><div><span className="gtm-section-kicker">INDEPENDENT EVALUATION</span><h2>Did the organization improve?</h2></div><Gauge size={22} /></header>
                  {evaluation ? <>
                    <div className="gtm-score-shift"><div><small>BEFORE</small><strong>{Math.round((evaluation.score_before ?? 0) * 100)}</strong></div><TrendingUp size={30} /><div className="after"><small>AFTER</small><strong>{Math.round((evaluation.score_after ?? 0) * 100)}</strong></div></div>
                    <ul>{evaluation.findings.map((finding) => <li key={finding}><Check size={14} /> {finding}</li>)}</ul>
                  </> : <div className="gtm-empty-panel"><BrainCircuit size={22} /> The Judge worker will compare the original and evolved GTM narrative.</div>}
                </section>
                <section className={`gtm-panel gtm-evolution ${evolution?.status === "promoted" ? "promoted" : ""}`}>
                  <header><div><span className="gtm-section-kicker">GOVERNED EVOLUTION</span><h2>Evidence becomes capability</h2></div><Sparkles size={22} /></header>
                  {evolution ? <>
                    <div className="gtm-version-shift"><span>{evolution.from_version}</span><ArrowRight size={18} /><strong>{evolution.to_version}</strong><i>{evolution.status}</i></div>
                    <h3>{titleCase(evolution.capability)}</h3><p>{evolution.hypothesis}</p>
                    <footer><span><ShieldCheck size={14} /> validated before promotion</span><strong>+{Math.round((evolution.benchmark_delta ?? 0) * 100)}% benchmark</strong></footer>
                  </> : <div className="gtm-empty-panel"><Sparkles size={22} /> Raven only promotes a capability after evaluation produces evidence.</div>}
                </section>
              </div>
            </>}
      </section>
    </div>
  </main>;
}
