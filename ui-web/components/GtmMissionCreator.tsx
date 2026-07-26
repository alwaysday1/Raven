"use client";

import { ArrowLeft, Languages, LoaderCircle, Network, Play } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useState } from "react";

import { useGtmLocale } from "@/lib/gtm-locale";
import type { GtmMission, GtmPlanNode } from "@/lib/rpc/types";

const DEFAULTS = {
  en: {
    title: "Promote Raven",
    objective: "Create and execute an evidence-based go-to-market plan that helps more developers understand, try, and adopt Raven."
  },
  zh: {
    title: "推广 Raven",
    objective: "制定并执行一套有证据支撑的市场推广方案，让更多开发者理解、试用并采用 Raven。"
  }
} as const;

async function requestJson<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  const payload = await response.json() as T & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

export function GtmMissionCreator() {
  const [locale, toggleLocale] = useGtmLocale();
  const [title, setTitle] = useState<string | null>(null);
  const [objective, setObjective] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string>();
  const [nodes, setNodes] = useState<GtmPlanNode[]>([]);
  const router = useRouter();
  const zh = locale === "zh";

  const submit = async () => {
    setSubmitting(true);
    setError(undefined);
    try {
      const created = await requestJson<{ mission: GtmMission }>("/api/gtm/missions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title ?? DEFAULTS[locale].title,
          objective: objective ?? DEFAULTS[locale].objective,
          template_id: "gtm",
          worker_timeout_seconds: 180,
          max_tool_iterations: 5
        })
      });
      setNodes(created.mission.plan?.nodes ?? []);
      await requestJson(`/api/gtm/missions/${created.mission.id}/run`, { method: "POST" });
      router.push("/gtm");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
      setSubmitting(false);
    }
  };

  return <main className="gtm-form-shell" lang={zh ? "zh-CN" : "en"}>
    <header className="gtm-guide-topbar">
      <Link href="/gtm"><ArrowLeft size={16} /> {zh ? "返回任务控制台" : "Back to Mission Control"}</Link>
      <button onClick={toggleLocale} type="button"><Languages size={15} /> {zh ? "EN" : "中文"}</button>
    </header>
    <section className="gtm-form-card">
      <div className="gtm-form-intro"><span><Network size={17} /> {zh ? "RAVEN 任务引擎" : "RAVEN MISSION ENGINE"}</span><h1>{zh ? "给 Raven 一个目标，获得可验证的真实交付" : "Give Raven an objective. Get verified delivery."}</h1><p>{zh ? "Raven 自动拆解目标、分配专业 Worker、执行任务、保存成果、评估质量，并为有效方法提出带证据的进化候选。" : "Raven decomposes the objective, assigns specialist workers, executes the work, preserves deliverables, evaluates quality, and proposes evidence-linked evolution candidates."}</p></div>
      <label><span>{zh ? "任务名称" : "Mission title"}</span><input onChange={(event) => setTitle(event.target.value)} value={title ?? DEFAULTS[locale].title} /></label>
      <label><span>{zh ? "目标" : "Objective"}</span><textarea onChange={(event) => setObjective(event.target.value)} rows={5} value={objective ?? DEFAULTS[locale].objective} /></label>
      <section className="gtm-mission-preview"><span>{zh ? "本次执行计划" : "Execution plan"}</span>{nodes.length
        ? nodes.map((node) => <Fragment key={node.id}><strong>{node.purpose}</strong><p>{[node.id, ...node.skill_refs.slice(0, 1)].join(" · ")}</p></Fragment>)
        : <p>{zh ? "Raven 会根据这个目标编译执行计划，只选择目标真正需要的节点，并为每个节点绑定对应的 Skill。" : "Raven compiles the plan from this objective, selects only the nodes the objective needs, and binds a Skill to each one."}</p>}</section>
      {error && <div className="gtm-error">{error}<p>{zh ? "如果提示 AgentLoop 不可用，请先返回 Raven Web 配置模型。" : "If AgentLoop is unavailable, return to Raven Web and configure a model first."}</p></div>}
      <button className="gtm-run-button" disabled={submitting || !(title ?? DEFAULTS[locale].title).trim() || !(objective ?? DEFAULTS[locale].objective).trim()} onClick={() => void submit()} type="button">{submitting ? <LoaderCircle className="spin" size={18} /> : <Play size={18} />}{zh ? "创建并开始执行" : "Create and start"}</button>
    </section>
  </main>;
}
