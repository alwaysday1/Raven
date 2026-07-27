"use client";

import {
  Activity,
  ArrowLeft,
  Bot,
  BrainCircuit,
  Check,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Cpu,
  FileStack,
  Gauge,
  Languages,
  Layers3,
  LoaderCircle,
  Plus,
  Network,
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
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { type GtmLocale, useGtmLocale } from "@/lib/gtm-locale";
import type {
  GtmArtifact,
  GtmMission,
  GtmMissionEvent,
  GtmPlanNode,
  GtmSkillInvocation,
  GtmWorkItem
} from "@/lib/rpc/types";

const COPY = {
  en: {
    artifacts: "ARTIFACTS",
    artifactsDescription: "durable, evidence-linked outputs",
    artifactsEmpty: "Artifacts appear as Skill-backed Work Items complete.",
    artifactsHeading: "Work survives the chat window",
    artifactsKicker: "SHARED ARTIFACTS",
    before: "BEFORE",
    benchmark: "evidence score",
    capabilityEmpty: "A Mission verdict does not automatically create or promote a capability candidate.",
    capabilityHeading: "Capability candidates remain separate from delivery",
    capabilityKicker: "GOVERNED CANDIDATES",
    completed: "completed",
    continuation: "OPERATING PLAYBOOK",
    continuationBody: "Review how Raven turns objectives into evaluated deliverables.",
    cost: "COST",
    costDescription: "Mission execution spend",
    currentLeader: "EXECUTION LEADER",
    currentLeaderBody: "Compiles the objective into a Skill-backed plan and directs Work Items.",
    currentMission: "CURRENT MISSION",
    evidenceLink: "evidence link",
    evidenceLinks: "evidence links",
    guide: "Operation guide",
    guideHint: "See how Raven executes and evaluates a Mission.",
    newMission: "New Mission",
    architecture: "Design",
    hostLive: "Raven Web is following the shared ledger live",
    language: "中文",
    leader: "Leader",
    ledgerHeading: "Mission activity",
    ledgerKicker: "LIVE LEDGER",
    loading: "Opening mission ledger…",
    missionControl: "Mission Control",
    missionId: "Mission",
    missionLead: "Mission lead",
    missions: "MISSIONS",
    noMission: "No Mission is active yet.",
    noMissionBody: "Create and run one directly from Raven Web.",
    online: "Raven ready",
    persistedBy: "PERSISTED BY",
    persistedByBody: "Mission Plan, Work Items, Skill Invocations, Artifacts, spend, Judge verdict, and candidate history.",
    progress: "progress",
    ravenPrinciple: "Raven turns objectives into auditable execution.",
    ravenPrincipleBody: "Plans, Skill Invocations, deliverables, cost, Judge verdicts, and candidates stay on one ledger.",
    routed: "SKILL-BOUND",
    routedDescription: "Plan Nodes resolve versioned Skills",
    status: "Status",
    sync: "Sync ledger",
    teamDescription: "Skill-backed Plan Nodes completed",
    teamHeading: "Plan Nodes resolve Skills at execution time",
    teamKicker: "MISSION PLAN",
    thesisFirst: "From objective",
    thesisSecond: "to verified delivery.",
    tokens: "TOKENS",
    tokensDescription: "visible across every Skill Invocation",
    validated: "candidate is not an automatic Skill upgrade",
    web: "Raven Web",
    workers: "PLAN NODES",
    continuityHeading: "One auditable path from objective to reusable capability.",
    continuityKicker: "MISSION EXECUTION LOOP",
    evaluationEmpty: "An independent Judge records whether the delivery meets the objective.",
    evaluationHeading: "Did the delivery meet the objective?",
    evaluationKicker: "INDEPENDENT JUDGE",
    after: "AFTER",
    nodeHost: "Host",
    nodeModel: "Model",
    nodeTools: "Tools",
    nodeContract: "Contract",
    nodeArtifacts: "Artifacts",
    nodeCost: "Cost",
    nodeSkillFallback: "unresolved",
    nodeHostFallback: "unassigned",
    nodeToolsFallback: "none",
    nodeContractFallback: "unknown",
    nodeAttemptLabel: "attempt"
  },
  zh: {
    artifacts: "成果",
    artifactsDescription: "可持久保存、带证据关联的输出",
    artifactsEmpty: "Skill-backed Work Item 完成后，成果会自动出现在这里。",
    artifactsHeading: "工作成果不会随对话结束而消失",
    artifactsKicker: "共享成果",
    before: "升级前",
    benchmark: "证据评分",
    capabilityEmpty: "Mission 结论不会自动创建或发布能力候选。",
    capabilityHeading: "能力候选与本次交付保持分离",
    capabilityKicker: "受控候选",
    completed: "已完成",
    continuation: "执行手册",
    continuationBody: "查看 Raven 如何把目标转化为经过评估的交付成果。",
    cost: "成本",
    costDescription: "Mission 执行成本",
    currentLeader: "执行负责人",
    currentLeaderBody: "把目标编译成 Skill-backed Plan，并调度 Work Item。",
    currentMission: "当前任务",
    evidenceLink: "条证据关联",
    evidenceLinks: "条证据关联",
    guide: "操作指南",
    guideHint: "查看 Raven 如何执行和评估 Mission。",
    newMission: "新建任务",
    architecture: "设计理念",
    hostLive: "Raven Web 正在实时跟随共享账本",
    language: "EN",
    leader: "主控",
    ledgerHeading: "任务活动记录",
    ledgerKicker: "实时账本",
    loading: "正在读取任务账本…",
    missionControl: "任务控制台",
    missionId: "任务",
    missionLead: "任务主控",
    missions: "任务列表",
    noMission: "当前还没有运行中的任务。",
    noMissionBody: "直接从 Raven Web 创建并执行一个任务。",
    online: "Raven 已就绪",
    persistedBy: "持续保存",
    persistedByBody: "Mission Plan、Work Item、Skill Invocation、Artifact、成本、Judge 结论和候选历史都会被保留。",
    progress: "进度",
    ravenPrinciple: "Raven 把目标转化为可审计的执行过程。",
    ravenPrincipleBody: "Plan、Skill Invocation、成果、成本、Judge 结论和候选都保存在同一条账本上。",
    routed: "SKILL 绑定",
    routedDescription: "Plan Node 解析到带版本的 Skill",
    status: "状态",
    sync: "同步账本",
    teamDescription: "Skill-backed Plan Node 已完成",
    teamHeading: "Plan Node 在执行时解析 Skill",
    teamKicker: "MISSION PLAN",
    thesisFirst: "从一个目标，",
    thesisSecond: "到可验证的真实交付。",
    tokens: "TOKEN",
    tokensDescription: "每次 Skill Invocation 的消耗都可追踪",
    validated: "候选不会自动升级 Skill",
    web: "返回 Raven Web",
    workers: "PLAN NODE",
    continuityHeading: "从目标到可复用能力，每一步都可追踪。",
    continuityKicker: "任务执行闭环",
    evaluationEmpty: "独立 Judge 会记录交付是否真正达到目标。",
    evaluationHeading: "交付是否真正达到目标？",
    evaluationKicker: "独立 JUDGE",
    after: "升级后",
    nodeHost: "主机",
    nodeModel: "模型",
    nodeTools: "工具",
    nodeContract: "契约",
    nodeArtifacts: "成果",
    nodeCost: "成本",
    nodeSkillFallback: "未解析",
    nodeHostFallback: "未分配",
    nodeToolsFallback: "无",
    nodeContractFallback: "未知",
    nodeAttemptLabel: "尝试"
  }
} as const;

const STAGES = {
  en: ["Plan compiled", "Work running", "Artifacts saved", "Strategy reviewed", "Delivery complete", "Judge recorded", "Candidate recorded", "Mission preserved"],
  zh: ["计划已编译", "执行中", "成果已保存", "策略已复核", "交付完成", "Judge 已记录", "候选已记录", "任务已保存"]
} as const;

const STATUS_LABELS: Record<string, string> = {
  cancelled: "已取消",
  canary: "灰度验证中",
  completed: "已完成",
  failed: "失败",
  pending: "等待中",
  promoted: "已升级",
  proposed: "已提出",
  rejected: "已拒绝",
  rolled_back: "已回滚",
  running: "执行中",
  validated: "已验证"
};

async function jsonRequest<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  const payload = await response.json() as T & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

function fetchMissions(): Promise<{ missions: GtmMission[] }> {
  return jsonRequest<{ missions: GtmMission[] }>("/api/gtm/missions", { cache: "no-store" });
}

function formatTokens(value: number, locale: GtmLocale): string {
  return new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

function formatTime(value: string, locale: GtmLocale): string {
  return new Intl.DateTimeFormat(locale === "zh" ? "zh-CN" : "en", { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(value));
}

function titleCase(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function localizedStatus(status: string, locale: GtmLocale): string {
  return locale === "zh" ? STATUS_LABELS[status] ?? status : status;
}

function eventLabel(event: GtmMissionEvent, locale: GtmLocale): string {
  if (locale === "en") return event.message;
  if (event.type === "mission.created") return "任务已创建，Raven 开始编译 Skill-backed Mission Plan。";
  if (event.type === "mission.draft") return "任务仍处于待启动状态。";
  if (event.type === "mission.active") return "任务正在执行中。";
  if (event.type === "mission.paused") return "任务已暂停。";
  if (event.type === "mission.completed") return "任务已完成交付。";
  if (event.type === "mission.failed") return "任务执行被质量门拦截。";
  if (event.type === "mission.resumed") return "Raven 从持久化成果恢复了任务执行。";
  if (event.type === "work_item.added") return "新的 Plan Node 已编译为 Work Item。";
  if (event.type === "work_item.queued") return `${event.actor} 已进入执行队列。`;
  if (event.type === "work_item.running") return `${event.actor} 正在执行。`;
  if (event.type === "work_item.completed") return `${event.actor} 已完成工作并记录结果。`;
  if (event.type === "work_item.failed") return `${event.actor} 执行失败，错误已记录。`;
  if (event.type === "work_item.cancelled") return `${event.actor} 的工作已取消。`;
  if (event.type === "artifact.created") return "新的成果已保存到共享账本。";
  if (event.type === "mission.handoff") return "任务主控已切换，全部执行状态保持不变。";
  if (event.type === "evaluation.recorded") return "独立 Judge 结论已记录。";
  if (event.type === "skill.invoked") return "已调用一个 Skill 执行工作项。";
  if (event.type === "skill.completed") return "Skill 执行完成并记录结果。";
  if (event.type === "evolution.proposed") return "已提出带证据的能力升级方案。";
  if (event.type === "evolution.validated") return "能力升级方案已通过验证。";
  if (event.type === "evolution.canary") return "能力升级方案进入灰度验证。";
  if (event.type === "evolution.promoted") return "新的能力版本已正式生效。";
  if (event.type === "evolution.rejected") return "能力升级方案被拒绝。";
  if (event.type === "evolution.rolled_back") return "能力升级方案已回滚。";
  return event.message;
}

function missionStage(mission: GtmMission): number {
  if (mission.metadata.demo === true) return Number(mission.metadata.demo_stage ?? 0);
  if (mission.handoffs.length) return 7;
  if (mission.evolutions.length) return 6;
  if (mission.evaluations.length) return 5;
  if (mission.artifacts.some((artifact) => artifact.kind === "campaign_plan")) return 4;
  if (mission.work_items.some((worker) => worker.model_tier === "premium" && worker.status === "completed")) return 3;
  if (mission.artifacts.length) return 2;
  if (mission.work_items.some((worker) => worker.status === "running" || worker.status === "completed")) return 1;
  return 0;
}

function NodeCard({
  locale,
  copy,
  item,
  node,
  invocations,
  artifactCount
}: {
  locale: GtmLocale;
  copy: typeof COPY.en | typeof COPY.zh;
  item: GtmWorkItem;
  node?: GtmPlanNode;
  invocations: GtmSkillInvocation[];
  artifactCount: number;
}) {
  const latest = invocations[invocations.length - 1];
  const skillRef = latest?.skill_id ?? item.skill_refs[0] ?? copy.nodeSkillFallback;
  const version = latest?.skill_version ? `@${latest.skill_version}` : "";
  // The ledger stays the preferred source because it is the only one that stays
  // correct across retries; demo and host-led work items are billed directly and
  // never open an invocation, so their own usage is the only source there.
  const totals = invocations.length
    ? invocations.reduce((sum, row) => ({
      cost: sum.cost + row.token_usage.cost_usd,
      tokens: sum.tokens + row.token_usage.input_tokens + row.token_usage.output_tokens
    }), { cost: 0, tokens: 0 })
    : { cost: item.usage.cost_usd, tokens: item.usage.input_tokens + item.usage.output_tokens };
  const tools = latest?.tool_names ?? [];
  return <article className={`gtm-node gtm-status-${item.status}`}>
    <header>
      <span className="gtm-node-icon"><Bot size={18} /></span>
      <span>
        <strong>{node ? titleCase(item.role) : item.label}</strong>
        <small className="gtm-node-skill">{skillRef}{version}</small>
      </span>
      <span className={`gtm-tier gtm-tier-${item.model_tier}`}>{item.model_tier}</span>
    </header>
    <p>{item.summary ?? node?.purpose ?? item.task}</p>
    <dl className="gtm-node-facts">
      <div><dt>{copy.nodeHost}</dt><dd>{latest?.host.label ?? item.assigned_host?.label ?? copy.nodeHostFallback}</dd></div>
      <div><dt>{copy.nodeModel}</dt><dd>{latest?.model ?? item.model}</dd></div>
      <div><dt>{copy.nodeTools}</dt><dd>{tools.length ? tools.join(", ") : copy.nodeToolsFallback}</dd></div>
      <div><dt>{copy.nodeContract}</dt><dd>{node?.output_contract_kind ?? copy.nodeContractFallback}</dd></div>
      <div><dt>{copy.nodeArtifacts}</dt><dd>{artifactCount}</dd></div>
      <div><dt>{copy.nodeCost}</dt><dd>${totals.cost.toFixed(2)}</dd></div>
    </dl>
    <footer>
      <span>{item.status === "completed" ? <Check size={13} /> : item.status === "running" ? <Activity size={13} /> : <Clock3 size={13} />} {localizedStatus(item.status, locale)}</span>
      <span>{formatTokens(totals.tokens, locale)} tok</span>
      {item.attempt > 0 && <span>{copy.nodeAttemptLabel} {item.attempt + 1}</span>}
    </footer>
  </article>;
}

function ArtifactCard({ artifact, copy, locale, onOpen, items }: { artifact: GtmArtifact; copy: typeof COPY.en | typeof COPY.zh; locale: GtmLocale; onOpen: () => void; items: GtmWorkItem[] }) {
  const producer = items.find((item) => item.id === artifact.producer_worker_id);
  return <button className="gtm-artifact" onClick={onOpen} type="button">
    <div className="gtm-artifact-kind"><FileStack size={15} /> {locale === "zh" ? artifact.kind.replaceAll("_", " ") : titleCase(artifact.kind)}</div>
    <h3>{artifact.title}</h3>
    <p>{artifact.summary}</p>
    <footer>
      <span>{producer?.label ?? copy.missionLead}</span>
      <span>{artifact.evidence.length} {artifact.evidence.length === 1 ? copy.evidenceLink : copy.evidenceLinks}</span>
    </footer>
  </button>;
}

function EventRow({ event, last, locale }: { event: GtmMissionEvent; last: boolean; locale: GtmLocale }) {
  return <li className={last ? "latest" : ""}>
    <span className="gtm-event-node">{event.type.includes("completed") || event.type.includes("promoted") ? <Check size={12} /> : <ChevronRight size={12} />}</span>
    <div><strong>{eventLabel(event, locale)}</strong><small>{event.actor} · {formatTime(event.at, locale)}</small></div>
  </li>;
}

export function GtmMissionControl() {
  const [locale, toggleLocale] = useGtmLocale();
  const [missions, setMissions] = useState<GtmMission[]>([]);
  const [selected, setSelected] = useState<GtmMission>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [openArtifact, setOpenArtifact] = useState<GtmArtifact>();
  const copy = COPY[locale];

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

  const stage = selected ? missionStage(selected) : 0;
  const completedItems = selected?.work_items.filter((item) => item.status === "completed").length ?? 0;
  const totalTokens = selected ? selected.usage.input_tokens + selected.usage.output_tokens : 0;
  const routedPercent = selected?.work_items.length ? Math.round((selected.work_items.filter((item) => item.skill_refs.length).length / selected.work_items.length) * 100) : 0;
  const evaluation = selected?.evaluations.at(-1);
  const evolution = selected?.evolutions.at(-1);
  const recentEvents = useMemo(() => selected?.events.slice(-10).reverse() ?? [], [selected]);
  const invocationsByItem = useMemo(() => {
    const map = new Map<string, GtmSkillInvocation[]>();
    for (const row of selected?.skill_invocations ?? []) {
      const bucket = map.get(row.work_item_id);
      if (bucket) bucket.push(row);
      else map.set(row.work_item_id, [row]);
    }
    return map;
  }, [selected]);
  const nodesById = useMemo(() => new Map((selected?.plan?.nodes ?? []).map((node) => [node.id, node])), [selected]);

  return <main className="gtm-shell" lang={locale === "zh" ? "zh-CN" : "en"}>
    <header className="gtm-topbar">
      <Link className="gtm-brand" href="/"><span><Sparkles size={16} /></span> Raven <small>{copy.missionControl}</small></Link>
      <nav>
        <span className="gtm-live"><i /> {copy.online}</span>
        <Link href="/gtm/new"><Plus size={15} /> {copy.newMission}</Link>
        <Link href="/gtm/architecture"><BrainCircuit size={15} /> {copy.architecture}</Link>
        <Link href="/gtm/guide"><Route size={15} /> {copy.guide}</Link>
        <button aria-label="Switch language" className="gtm-language-button" onClick={toggleLocale} type="button"><Languages size={15} /> {copy.language}</button>
        <button className="gtm-sync-button" onClick={() => void loadMissions()} type="button"><RefreshCw size={15} /> {copy.sync}</button>
        <Link href="/"><ArrowLeft size={15} /> {copy.web}</Link>
      </nav>
    </header>

    <div className="gtm-layout">
      <aside className="gtm-mission-rail">
        <div className="gtm-rail-heading"><span>{copy.missions}</span></div>
        {missions.map((mission) => <button className={mission.id === selected?.id ? "active" : ""} key={mission.id} onClick={() => setSelected(mission)}>
          <span className="gtm-mission-mark"><Target size={15} /></span>
          <span><strong>{mission.title}</strong><small>{mission.leader.label} · {copy.progress} {missionStage(mission)}/7</small></span>
          <i className={`gtm-mission-state ${mission.status}`} />
        </button>)}
        {!loading && missions.length === 0 && <div className="gtm-rail-empty"><Network size={24} /><p>{copy.noMission}</p></div>}
        <div className="gtm-rail-principle"><ShieldCheck size={16} /><p><strong>{copy.ravenPrinciple}</strong> {copy.ravenPrincipleBody}</p></div>
      </aside>

      <section className="gtm-main">
        {loading ? <div className="gtm-loading"><LoaderCircle className="spin" size={28} /> {copy.loading}</div>
          : !selected ? <div className="gtm-welcome">
            <span><Network size={30} /></span><h1>{copy.noMission}</h1><p>{copy.noMissionBody}</p>
            <Link className="gtm-guide-cta" href="/gtm/new"><Plus size={17} /> {copy.newMission}</Link>
          </div>
            : <>
              <section className="gtm-hero">
                <div className="gtm-kicker"><span>{copy.missionControl}</span><i /> {copy.ledgerKicker}</div>
                <div className="gtm-hero-grid">
                  <div>
                    <h1>{copy.thesisFirst}<br /><em>{copy.thesisSecond}</em></h1>
                    <p>{selected.objective}</p>
                  </div>
                  <div className="gtm-mission-card">
                    <span><Target size={14} /> {copy.currentMission}</span>
                    <h2>{selected.title}</h2>
                    <dl>
                      <div><dt>{copy.leader}</dt><dd>{selected.leader.label}</dd></div>
                      <div><dt>{copy.status}</dt><dd>{localizedStatus(selected.status, locale)}</dd></div>
                    </dl>
                    <footer>{copy.missionId} {selected.id.slice(-8)}</footer>
                  </div>
                </div>
                <div className="gtm-stage-track">
                  {STAGES[locale].map((label, index) => <div className={index < stage ? "complete" : index === stage ? "active" : ""} key={label}>
                    <span>{index < stage ? <Check size={12} /> : index + 1}</span><small>{label}</small>
                  </div>)}
                </div>
                <div className="gtm-operation-hint"><Activity size={14} /><span>{copy.hostLive}</span><Link href="/gtm/guide">{copy.guideHint}</Link></div>
              </section>

              {error && <div className="gtm-error">{error}</div>}

              <section className="gtm-metrics">
                <article><span><UsersRound size={17} /> {copy.workers}</span><strong>{completedItems}<small> / {selected.work_items.length}</small></strong><p>{copy.teamDescription}</p></article>
                <article><span><FileStack size={17} /> {copy.artifacts}</span><strong>{selected.artifacts.length}</strong><p>{copy.artifactsDescription}</p></article>
                <article><span><Gauge size={17} /> {copy.tokens}</span><strong>{formatTokens(totalTokens, locale)}</strong><p>{copy.tokensDescription}</p></article>
                <article><span><Zap size={17} /> {copy.routed}</span><strong>{routedPercent}%</strong><p>{copy.routedDescription}</p></article>
                <article><span><CircleDollarSign size={17} /> {copy.cost}</span><strong>${selected.usage.cost_usd.toFixed(2)}</strong><p>{copy.costDescription}</p></article>
              </section>

              <section className="gtm-panel gtm-continuity">
                <header><div><span className="gtm-section-kicker">{copy.continuityKicker}</span><h2>{copy.continuityHeading}</h2></div><Route size={24} /></header>
                <div className="gtm-host-flow gtm-host-flow-clean">
                  <article className="active"><span className="gtm-host-logo leader">{selected.leader.label.slice(0, 1)}</span><div><small>{copy.currentLeader}</small><strong>{selected.leader.label}</strong><p>{copy.currentLeaderBody}</p></div></article>
                  <article className="raven active"><span className="gtm-host-logo raven"><Network size={22} /></span><div><small>{copy.persistedBy}</small><strong>Raven</strong><p>{copy.persistedByBody}</p></div></article>
                  <Link className="gtm-continuation-link" href="/gtm/guide"><span className="gtm-host-logo playbook"><Route size={20} /></span><div><small>{copy.continuation}</small><strong>{locale === "zh" ? "查看完整执行方法" : "Review the execution method"}</strong><p>{copy.continuationBody}</p></div></Link>
                </div>
              </section>

              <div className="gtm-two-column">
                <section className="gtm-panel">
                  <header><div><span className="gtm-section-kicker">{copy.teamKicker}</span><h2>{copy.teamHeading}</h2></div><Cpu size={22} /></header>
                  <div className="gtm-node-grid">{selected.work_items.map((item) => <NodeCard
                    artifactCount={selected.artifacts.filter((artifact) => artifact.producer_worker_id === item.id).length}
                    copy={copy}
                    invocations={invocationsByItem.get(item.id) ?? []}
                    item={item}
                    key={item.id}
                    locale={locale}
                    node={nodesById.get(item.plan_node_id ?? item.role)}
                  />)}</div>
                </section>
                <section className="gtm-panel gtm-timeline">
                  <header><div><span className="gtm-section-kicker">{copy.ledgerKicker}</span><h2>{copy.ledgerHeading}</h2></div><Activity size={22} /></header>
                  <ol>{recentEvents.map((event, index) => <EventRow event={event} key={event.id} last={index === 0} locale={locale} />)}</ol>
                </section>
              </div>

              <section className="gtm-panel">
                <header><div><span className="gtm-section-kicker">{copy.artifactsKicker}</span><h2>{copy.artifactsHeading}</h2></div><Layers3 size={22} /></header>
                {selected.artifacts.length ? <div className="gtm-artifact-grid">{selected.artifacts.map((artifact) => <ArtifactCard artifact={artifact} copy={copy} key={artifact.id} locale={locale} onOpen={() => setOpenArtifact(artifact)} items={selected.work_items} />)}</div>
                  : <div className="gtm-empty-panel"><FileStack size={22} /> {copy.artifactsEmpty}</div>}
              </section>

              <div className="gtm-two-column gtm-outcomes">
                <section className="gtm-panel gtm-evaluation">
                  <header><div><span className="gtm-section-kicker">{copy.evaluationKicker}</span><h2>{copy.evaluationHeading}</h2></div><Gauge size={22} /></header>
                  {evaluation ? <>
                    <div className="gtm-score-shift"><div><small>{copy.before}</small><strong>{Math.round((evaluation.score_before ?? 0) * 100)}</strong></div><TrendingUp size={30} /><div className="after"><small>{copy.after}</small><strong>{Math.round((evaluation.score_after ?? 0) * 100)}</strong></div></div>
                    <ul>{evaluation.findings.map((finding) => <li key={finding}><Check size={14} /> {finding}</li>)}</ul>
                  </> : <div className="gtm-empty-panel"><BrainCircuit size={22} /> {copy.evaluationEmpty}</div>}
                </section>
                <section className={`gtm-panel gtm-evolution ${evolution?.status === "promoted" ? "promoted" : ""}`}>
                  <header><div><span className="gtm-section-kicker">{copy.capabilityKicker}</span><h2>{copy.capabilityHeading}</h2></div><Sparkles size={22} /></header>
                  {evolution ? <>
                    <div className="gtm-version-shift"><span>{evolution.from_version}</span><ChevronRight size={18} /><strong>{evolution.to_version}</strong><i>{localizedStatus(evolution.status, locale)}</i></div>
                    <h3>{titleCase(evolution.capability)}</h3><p>{evolution.hypothesis}</p>
                    <footer><span><ShieldCheck size={14} /> {copy.validated}</span><strong>{Math.round((evolution.benchmark_delta ?? 0) * 100)}% {copy.benchmark}</strong></footer>
                  </> : <div className="gtm-empty-panel"><Sparkles size={22} /> {copy.capabilityEmpty}</div>}
                </section>
              </div>
            </>}
      </section>
    </div>
    {openArtifact && <div className="gtm-artifact-modal" onClick={() => setOpenArtifact(undefined)} role="presentation"><article onClick={(event) => event.stopPropagation()}><header><div><small>{titleCase(openArtifact.kind)}</small><h2>{openArtifact.title}</h2></div><button onClick={() => setOpenArtifact(undefined)} type="button">×</button></header><div className="gtm-artifact-content"><ReactMarkdown remarkPlugins={[remarkGfm]}>{openArtifact.content}</ReactMarkdown></div></article></div>}
  </main>;
}
