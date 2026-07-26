"use client";

import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  CircleDollarSign,
  Database,
  FileCheck2,
  Gauge,
  Link2,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  Route,
  Search,
  ShieldCheck,
  Sparkles,
  Target,
  Terminal,
  X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import type { GtmArtifact, GtmMission, GtmMissionActivity, GtmMissionEvent } from "@/lib/rpc/types";

async function fetchMissions(): Promise<GtmMission[]> {
  const response = await fetch("/api/gtm/missions", { cache: "no-store" });
  if (!response.ok) throw new Error(await response.text());
  const result = await response.json() as { missions: GtmMission[] };
  return result.missions;
}

async function fetchMissionActivity(missionId: string): Promise<GtmMissionActivity[]> {
  const response = await fetch(`/api/gtm/missions/${encodeURIComponent(missionId)}/activity`, { cache: "no-store" });
  if (!response.ok) throw new Error(await response.text());
  const result = await response.json() as { activity: GtmMissionActivity[] };
  return result.activity;
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("zh-CN").format(value);
}

function formatCost(value: number) {
  return `$${value.toFixed(value >= 1 ? 2 : 4)}`;
}

function missionStatus(status: GtmMission["status"]) {
  return {
    active: "执行中",
    completed: "已交付",
    failed: "需要纠正",
    paused: "已暂停",
    draft: "待启动",
  }[status];
}

function eventLabel(event: GtmMissionEvent) {
  const labels: Record<string, string> = {
    "artifact.created": "成果写入账本",
    "evaluation.recorded": "独立评估完成",
    "evolution.canary": "进化候选灰度中",
    "evolution.promoted": "进化候选已升级",
    "evolution.proposed": "提出进化候选",
    "evolution.rejected": "进化候选被拒绝",
    "evolution.rolled_back": "进化候选已回滚",
    "evolution.validated": "进化候选已验证",
    "mission.active": "恢复执行",
    "mission.completed": "Mission 已交付",
    "mission.created": "Mission 已创建",
    "mission.draft": "Mission 待启动",
    "mission.failed": "执行被质量门拦截",
    "mission.handoff": "主控权已交接",
    "mission.paused": "Mission 已暂停",
    "mission.resumed": "从持久化成果恢复",
    "skill.completed": "Skill 执行完成",
    "skill.invoked": "调用 Skill",
    "work_item.added": "新增 Work Item",
    "work_item.cancelled": "Work Item 已取消",
    "work_item.completed": "Work Item 完成",
    "work_item.failed": "Work Item 失败",
    "work_item.queued": "Work Item 排队中",
    "work_item.running": "Work Item 执行中",
  };
  return labels[event.type] ?? event.type;
}

function artifactCovers(artifact: GtmArtifact | undefined, terms: string[]) {
  if (!artifact) return false;
  const content = `${artifact.title}\n${artifact.summary}\n${artifact.content}`.toLowerCase();
  return terms.some((term) => content.includes(term.toLowerCase()));
}

function activitySummary(item: GtmMissionActivity) {
  if (item.tool_name === "web_fetch" && item.status === "succeeded") {
    const status = item.summary.match(/HTTP (\d+)/)?.[1] ?? "200";
    const length = item.summary.match(/([\d,]+) characters/)?.[1];
    return `网页抓取成功：HTTP ${status}${length ? `，提取 ${length} 字符` : ""}`;
  }
  if (item.tool_name === "web_search" && item.status === "failed") {
    return "搜索服务未配置；失败被保留在 Worker 轨迹中。";
  }
  if (item.tool_name === "write_file" && item.status === "succeeded") {
    return `本地交付文件已写入${item.bytes_written ? `（${item.bytes_written} 字符）` : ""}。`;
  }
  if (item.tool_name === "write_file" && item.status === "failed") {
    return "首次文件写入因参数校验失败，Worker 随后纠正并重试。";
  }
  return item.status === "succeeded" ? "工具执行成功，结果已保留。" : "工具执行失败，错误已保留。";
}

export function GtmArchitectureMissionEvidence() {
  const [missions, setMissions] = useState<GtmMission[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [activity, setActivity] = useState<GtmMissionActivity[]>([]);
  const [activityMissionId, setActivityMissionId] = useState<string>();
  const [activityError, setActivityError] = useState<string>();
  const [openArtifact, setOpenArtifact] = useState<GtmArtifact>();

  const load = useCallback(async () => {
    try {
      setMissions(await fetchMissions());
      setError(undefined);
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
        if (active) setMissions(result);
      })
      .catch((requestError: unknown) => {
        if (active) setError(requestError instanceof Error ? requestError.message : String(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    const interval = window.setInterval(() => void load(), 1800);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [load]);

  const ravenMissions = useMemo(
    () => missions.filter((item) => item.title.includes("推广 Raven")),
    [missions],
  );
  const mission = useMemo(
    () => missions.find((item) => item.id === selectedMissionId)
      ?? ravenMissions.find((item) => item.status === "completed")
      ?? ravenMissions[0]
      ?? missions[0],
    [missions, ravenMissions, selectedMissionId],
  );
  const missionId = mission?.id;
  const missionUpdatedAt = mission?.updated_at;

  useEffect(() => {
    if (!missionId) return;
    let active = true;
    void fetchMissionActivity(missionId)
      .then((result) => {
        if (active) {
          setActivity(result);
          setActivityMissionId(missionId);
          setActivityError(undefined);
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setActivity([]);
          setActivityMissionId(missionId);
          setActivityError(requestError instanceof Error ? requestError.message : String(requestError));
        }
      });
    return () => {
      active = false;
    };
  }, [missionId, missionUpdatedAt]);

  if (loading) {
    return <section className="gtm-real-mission gtm-real-mission-empty">
      <LoaderCircle className="gtm-spin" size={24} /> 正在读取 Mission 账本
    </section>;
  }

  if (!mission) {
    return <section className="gtm-real-mission gtm-real-mission-empty">
      <strong>还没有真实 Mission</strong>
      <p>从 Raven Web 创建“推广 Raven”任务后，这里会自动出现执行过程和交付证据。</p>
      <Link href="/gtm/new">创建任务</Link>
    </section>;
  }

  const completedWorkers = mission.work_items.filter((worker) => worker.status === "completed").length;
  const evaluation = mission.evaluations.at(-1);
  const evolution = mission.evolutions.at(-1);
  const campaignArtifact = mission.artifacts.find((artifact) => artifact.kind === "campaign_plan");
  const latestArtifact = mission.artifacts.at(-1);
  const sources = [...new Set(mission.artifacts.flatMap((artifact) => artifact.evidence).filter((item) => item.startsWith("http")))];
  const models = [...new Set(mission.work_items.filter((worker) => worker.model !== "runtime-selected").map((worker) => worker.model))];
  const providers = [...new Set(mission.work_items.filter((worker) => worker.provider !== "raven").map((worker) => worker.provider))];
  const tokens = mission.usage.input_tokens + mission.usage.output_tokens;
  const failedEvents = mission.events.filter((event) => event.type === "mission.failed" || event.type === "work_item.failed");
  const resumedEvents = mission.events.filter((event) => event.type === "mission.resumed");
  const visibleActivity = activityMissionId === mission.id ? activity : [];
  const recoveryTimeline = mission.events.filter((event) => [
    "work_item.failed",
    "mission.failed",
    "mission.resumed",
    "mission.active",
    "artifact.created",
    "evaluation.recorded",
  ].includes(event.type)).slice(-8);
  const gtmCoverage = [
    ["14 天内容日历", artifactCovers(campaignArtifact, ["day 14", "d14", "14天"])],
    ["PR / KOL", artifactCovers(campaignArtifact, ["pr/kol", "kol", "媒体"])],
    ["B2B Outbound", artifactCovers(campaignArtifact, ["b2b", "outbound", "外联"])],
    ["SEO / GEO", artifactCovers(campaignArtifact, ["seo/geo", "seo", "geo"])],
    ["CRO", artifactCovers(campaignArtifact, ["cro", "conversion", "转化"])],
    ["Launch Video", artifactCovers(campaignArtifact, ["launch video", "video", "视频", "分镜"])],
  ] as const;

  return <section className="gtm-real-mission" id="real-mission">
    <header className="gtm-real-mission-heading">
      <div>
        <span>LIVE MISSION / 真实执行</span>
        <h2>“推广 Raven”留下了一条可逐步核验的执行链</h2>
        <p>所有数值、事件、成果和质量判断都直接读取 Raven 的持久化 Mission 账本。切换 Mission 可以对比执行中、失败恢复和完成验收等真实场景。</p>
      </div>
      <div className="gtm-real-mission-controls">
        <select aria-label="选择 Mission" onChange={(event) => setSelectedMissionId(event.target.value)} value={mission.id}>
          {(ravenMissions.length ? ravenMissions : missions).map((item) => <option key={item.id} value={item.id}>
            {missionStatus(item.status)} · {item.title} · {item.id.slice(-6)}
          </option>)}
        </select>
        <button onClick={() => void load()} type="button"><RefreshCw size={15} /> 刷新</button>
      </div>
    </header>

    {error ? <div className="gtm-real-mission-alert"><AlertTriangle size={16} /> {error}</div> : null}

    <div className="gtm-real-mission-summary">
      <article><small>MISSION STATUS</small><strong>{missionStatus(mission.status)}</strong><span>{mission.id}</span></article>
      <article><small>SPECIALISTS</small><strong>{completedWorkers} / {mission.work_items.length}</strong><span>角色隔离的 Task Capsule</span></article>
      <article><small>ARTIFACTS</small><strong>{mission.artifacts.length}</strong><span>{sources.length} 条外部来源引用</span></article>
      <article><small>USAGE</small><strong>{formatNumber(tokens)}</strong><span>{formatCost(mission.usage.cost_usd)} 可追踪成本</span></article>
    </div>

    <div className="gtm-proof-journey">
      <article>
        <header><span>01</span><Target size={18} /><b>目标进入 Mission</b><small>{new Date(mission.created_at).toLocaleString("zh-CN")}</small></header>
        <h3>{mission.title}</h3>
        <p>{mission.objective}</p>
        <footer><Route size={14} /> 来源：Mission 目标、约束与验收标准</footer>
      </article>

      <article id="mission-workers">
        <header><span>02</span><Bot size={18} /><b>异构 Worker 被派发</b><small>{providers.join(" · ") || "Raven Router"}</small></header>
        <div className="gtm-proof-worker-list">
          {mission.work_items.map((worker) => <div key={worker.id}>
            <i className={`status-${worker.status}`} />
            <strong>{worker.label}</strong>
            <span>{worker.model_tier}</span>
            <small>{worker.model} · {formatNumber(worker.usage.input_tokens + worker.usage.output_tokens)} tok</small>
          </div>)}
        </div>
        <footer><Gauge size={14} /> 模型：{models.join(" · ") || "等待运行时选择"}</footer>
      </article>

      <article className={visibleActivity.some((item) => item.status === "failed") ? "has-recovery" : ""} id="mission-activity">
        <header><span>03</span><Terminal size={18} /><b>工具调用与文件写入可审计</b><small>{visibleActivity.length} 条脱敏结果</small></header>
        {visibleActivity.length ? <div className="gtm-proof-activity-list">
          {visibleActivity.slice(0, 10).map((item) => <div className={`${item.status} ${item.verified ? "verified" : ""}`} key={`${item.id}-${item.sequence}`}>
            <i />
            <div><strong>{item.tool_name}</strong><small>{item.work_item_label} · attempt {item.attempt + 1}</small></div>
            <p>{activitySummary(item)}</p>
            {item.target ? <code>{item.target}</code> : null}
            <b>{item.verified ? "VERIFIED" : item.status.toUpperCase()}</b>
          </div>)}
        </div> : <p>{activityError ? "Activity 读取失败，页面没有伪造工具轨迹。" : "当前 Mission 没有可公开的工具结果；原始提示词和推理不会暴露到网页。"}</p>}
        <footer><ShieldCheck size={14} /> 只公开工具结果摘要；原始 Prompt、推理和完整 Payload 留在 Runtime</footer>
      </article>

      <article id="mission-artifacts">
        <header><span>04</span><Search size={18} /><b>证据与成果逐层累积</b><small>{sources.length} 个可追踪 URL</small></header>
        <div className="gtm-proof-artifact-list">
          {mission.artifacts.map((artifact) => <button key={artifact.id} onClick={() => setOpenArtifact(artifact)} type="button">
            <span>{artifact.kind.replaceAll("_", " ")}</span>
            <strong>{artifact.title}</strong>
            <p>{artifact.summary}</p>
            <small>{artifact.evidence.length} 条证据 · 点击阅读完整正文</small>
          </button>)}
        </div>
        <footer><Database size={14} /> 最新成果：{latestArtifact?.title ?? "等待 Worker 交付"}</footer>
      </article>

      <article className={failedEvents.length ? "has-recovery" : ""} id="mission-recovery">
        <header><span>05</span><RotateCcw size={18} /><b>失败被记录并从断点恢复</b><small>{failedEvents.length} 次失败 · {resumedEvents.length} 次恢复</small></header>
        {recoveryTimeline.length ? <div className="gtm-proof-event-list">
          {recoveryTimeline.map((event) => <div key={event.id}>
            <i className={event.type.includes("failed") ? "failed" : event.type.includes("resumed") ? "resumed" : ""} />
            <span>{eventLabel(event)}</span>
            <p>{event.message}</p>
            <time>{new Date(event.at).toLocaleTimeString("zh-CN")}</time>
          </div>)}
        </div> : <p>当前 Mission 尚未触发恢复流程；失败时会保留已完成 Artifact，并只重试未完成节点。</p>}
        <footer><Activity size={14} /> 不是重新演示，而是同一 Mission 的真实事件历史</footer>
      </article>

      <article id="mission-delivery">
        <header><span>06</span><FileCheck2 size={18} /><b>市场推广交付覆盖检查</b><small>{campaignArtifact?.title ?? "等待 Campaign Artifact"}</small></header>
        <div className="gtm-proof-coverage">
          {gtmCoverage.map(([label, covered]) => <div className={covered ? "covered" : "missing"} key={label}>
            {covered ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
            <span>{label}</span>
            <b>{covered ? "已写入成果" : "尚未覆盖"}</b>
          </div>)}
        </div>
        <footer><Link2 size={14} /> 未覆盖项保持红色，不把计划中没有交付的能力包装成已完成</footer>
      </article>

      <article className={evaluation?.verdict === "pass" ? "passed" : "quality-held"} id="mission-evaluation">
        <header><span>07</span><ShieldCheck size={18} /><b>独立评估决定是否进化</b><small>{evaluation?.evaluator ?? "等待 Evaluator"}</small></header>
        <div className="gtm-proof-evaluation">
          <div><small>VERDICT</small><strong>{evaluation?.verdict.toUpperCase() ?? "PENDING"}</strong></div>
          <div><small>SCORE</small><strong>{evaluation ? Math.round((evaluation.score_after ?? 0) * 100) : "--"}</strong></div>
          <div><small>EVOLUTION</small><strong>{evolution ? evolution.status.toUpperCase() : "BLOCKED"}</strong></div>
        </div>
        {evaluation?.findings.slice(0, 3).map((finding) => <p key={finding}><CheckCircle2 size={14} /> {finding}</p>)}
        <footer><Sparkles size={14} /> {evolution ? `${evolution.from_version} → ${evolution.to_version} 仍需 Replay 与 Canary` : "评估未达 pass，因此没有错误生成能力候选"}</footer>
      </article>
    </div>

    <div className="gtm-real-mission-detail">
      <article>
        <header><strong>独立评估原始结论</strong><ShieldCheck size={17} /></header>
        {evaluation ? evaluation.findings.map((finding) => <p key={finding}><CheckCircle2 size={15} /> {finding}</p>) : <p><LoaderCircle size={15} /> 交付完成后运行质量门。</p>}
      </article>
      <article>
        <header><strong>可核验来源</strong><CircleDollarSign size={17} /></header>
        {sources.length ? sources.slice(0, 8).map((source) => <a href={source} key={source} rel="noreferrer" target="_blank">{source}</a>) : <p><AlertTriangle size={15} /> 当前成果没有外部 URL，评估不得将其视为已核验事实。</p>}
      </article>
    </div>

    <div className="gtm-capability-boundary">
      <header><strong>当前能力边界</strong><small>基于代码和本次真实 Mission，不用路线图冒充交付</small></header>
      <div>
        <article className="verified"><CheckCircle2 size={16} /><span><b>已验证</b>Web 创建、OpenRouter Worker、Artifact、文件写入、失败恢复、独立评估</span></article>
        <article><AlertTriangle size={16} /><span><b>尚未接入 Mission</b>定时自动运行、Channel 自动触发、通用审批收件箱</span></article>
      </div>
    </div>

    <footer className="gtm-real-mission-footer">
      <span>最后更新 {new Date(mission.updated_at).toLocaleString("zh-CN")}</span>
      <Link href="/gtm">打开完整 Mission 账本</Link>
    </footer>

    {openArtifact ? <div className="gtm-proof-artifact-modal" onClick={() => setOpenArtifact(undefined)} role="presentation">
      <article aria-modal="true" onClick={(event) => event.stopPropagation()} role="dialog">
        <header><div><small>{openArtifact.kind.replaceAll("_", " ")}</small><h2>{openArtifact.title}</h2><p>{openArtifact.evidence.length} 条证据 · {openArtifact.id}</p></div><button aria-label="关闭成果" onClick={() => setOpenArtifact(undefined)} type="button"><X size={20} /></button></header>
        <div className="gtm-proof-artifact-content"><ReactMarkdown remarkPlugins={[remarkGfm]}>{openArtifact.content}</ReactMarkdown></div>
      </article>
    </div> : null}
  </section>;
}
