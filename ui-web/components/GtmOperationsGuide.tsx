"use client";

import { ArrowLeft, Check, Languages, Network, Route } from "lucide-react";
import Link from "next/link";

import { useGtmLocale } from "@/lib/gtm-locale";

const CONTENT = {
  en: {
    back: "Back to Mission Control",
    language: "中文",
    eyebrow: "MISSION OPERATIONS",
    title: "Run a real Mission from Raven Web",
    intro: "Start with one objective. Raven assigns specialists, executes the work, preserves deliverables, evaluates quality, and proposes evidence-linked evolution candidates.",
    steps: [
      ["Configure a model", "Open Raven Web Models and connect a provider. Mission workers use the same production AgentLoop and tools as Raven conversations."],
      ["Create the Mission", "Open New Mission and describe the concrete outcome you want for promoting Raven."],
      ["Start execution", "Select Create and start. Raven creates the Worker team and runs each specialist with an isolated conversation and Task Capsule."],
      ["Observe execution", "Mission Control refreshes automatically. Watch Worker status, model, tokens, cost, events, Evaluation, and Evolution."],
      ["Review deliverables", "Open an Artifact card to read the complete Markdown result. Every Artifact retains its producer and evidence references."],
      ["Review the evolution candidate", "A successful Mission may propose an evidence-linked candidate. Promotion still requires replay, canary comparison, and an explicit governed decision."]
    ],
    checks: ["All Workers complete or expose a concrete failure", "Artifact content is readable and decision-ready", "Usage and cost are recorded", "Evaluation evidence exists before capability promotion"],
    newMission: "Create a Mission",
    architecture: "Read the design"
  },
  zh: {
    back: "返回任务控制台",
    language: "EN",
    eyebrow: "任务操作手册",
    title: "从 Raven Web 运行一个真实任务",
    intro: "从一个目标开始，Raven 自动派发专业角色、执行任务、保存成果、评估质量，并提出带证据的进化候选。",
    steps: [
      ["配置模型", "在 Raven Web 的模型面板连接 Provider。Mission Worker 使用 Raven 对话相同的生产 AgentLoop 和工具。"],
      ["创建任务", "打开“新建任务”，描述你希望“推广 Raven”最终取得的具体结果。"],
      ["开始执行", "点击“创建并开始执行”。Raven 创建 Worker 团队，并用独立会话和 Task Capsule 运行每个专业角色。"],
      ["观察执行", "任务控制台会自动刷新。可以实时查看 Worker 状态、模型、Token、成本、事件、评估和进化候选。"],
      ["验收交付物", "点击任意 Artifact 卡片阅读完整 Markdown 成果。每个成果都保留生产者和证据引用。"],
      ["审查进化候选", "成功的 Mission 可以提出带证据的候选，但仍需经过历史任务回放、Canary 对比和明确的受控决策后才能升级。"]
    ],
    checks: ["所有 Worker 完成，或显示具体失败原因", "Artifact 内容完整且可以用于决策", "Token 和成本已记录", "能力升级前存在独立评估证据"],
    newMission: "新建任务",
    architecture: "阅读设计理念"
  }
} as const;

export function GtmOperationsGuide() {
  const [locale, toggleLocale] = useGtmLocale();
  const copy = CONTENT[locale];
  return <main className="gtm-guide-shell" lang={locale === "zh" ? "zh-CN" : "en"}>
    <header className="gtm-guide-topbar"><Link href="/gtm"><ArrowLeft size={16} /> {copy.back}</Link><button onClick={toggleLocale} type="button"><Languages size={15} /> {copy.language}</button></header>
    <article className="gtm-guide-document">
      <header className="gtm-guide-intro"><span><Network size={17} /> {copy.eyebrow}</span><h1>{copy.title}</h1><p>{copy.intro}</p><div className="gtm-guide-actions"><Link href="/gtm/new">{copy.newMission}</Link><Link href="/gtm/architecture">{copy.architecture}</Link></div></header>
      <ol className="gtm-guide-steps">{copy.steps.map(([title, description], index) => <li key={title}><span className="gtm-guide-step-number">{String(index + 1).padStart(2, "0")}</span><div className="gtm-guide-step-content"><h2>{title}</h2><p>{description}</p></div></li>)}</ol>
      <section className="gtm-guide-verification"><h2>{locale === "zh" ? "验收清单" : "Acceptance checklist"}</h2><ul>{copy.checks.map((item) => <li key={item}><Check size={15} /> {item}</li>)}</ul></section>
      <aside className="gtm-guide-note"><Route size={18} />{locale === "zh" ? "验收重点不是对话是否精彩，而是成果是否完整、证据是否可追踪、能力升级是否经过验证。" : "Judge the Mission by complete deliverables, traceable evidence, and validated capability improvement, not by conversational polish."}</aside>
    </article>
  </main>;
}
