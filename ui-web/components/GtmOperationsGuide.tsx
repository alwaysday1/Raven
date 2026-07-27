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
    intro: "Start with one objective. Raven compiles a Skill-backed Mission Plan, executes only the required nodes, validates every Artifact, and records an independent verdict.",
    steps: [
      ["Configure a model", "Open Raven Web Models and connect a provider. Plan Nodes run through the same production AgentLoop and tool registry as Raven conversations."],
      ["Write an explicit objective", "Mention content, SEO, GEO, or blog to add the Content node. Mention launch, campaign, 14, outbound, or PR to add the Campaign node."],
      ["Compile and start", "Select Create and start. Raven creates the Mission, compiles a 4, 5, or 6-node plan, resolves each SKILL.md, and starts execution."],
      ["Observe Work Items", "Mission Control refreshes automatically. Each node shows its resolved Skill, version, host, model, tools actually called, tokens, and cost."],
      ["Review verified Artifacts", "Open an Artifact card to read the complete Markdown result, Contract outcome, producer Skill Invocation, and evidence references."],
      ["Read the Judge verdict", "The independent Judge returns pass, improve, or fail from the objective, Contracts, Artifacts, evidence, time, and cost. A verdict never upgrades a Skill automatically."]
    ],
    checks: ["The node set matches the objective", "Every Work Item resolves a versioned Skill", "Artifacts pass their declared Contracts", "Tokens, cost, and actual tools are recorded", "The Judge verdict is stored separately from production"],
    newMission: "Create a Mission",
    architecture: "Read the design"
  },
  zh: {
    back: "返回任务控制台",
    language: "EN",
    eyebrow: "任务操作手册",
    title: "从 Raven Web 运行一个真实任务",
    intro: "从一个目标开始，Raven 编译 Skill-backed Mission Plan，只执行目标需要的节点，验证每个 Artifact，并记录独立 Judge 结论。",
    steps: [
      ["配置模型", "在 Raven Web 的模型面板连接 Provider。Plan Node 使用 Raven 对话相同的生产 AgentLoop 和工具注册表。"],
      ["写清目标", "目标包含内容、SEO、GEO 或文章时加入 Content；包含推广、发布、计划、14、Outbound 或 PR 时加入 Campaign。"],
      ["编译并启动", "点击“创建并开始执行”。Raven 创建 Mission，编译 4、5 或 6 节点计划，解析每个 SKILL.md 后开始执行。"],
      ["观察 Work Item", "任务控制台自动刷新。每个节点展示真实 Skill、版本、Host、模型、实际调用工具、Token 和成本。"],
      ["验收 Artifact", "点击 Artifact 卡片阅读完整 Markdown、Contract 结果、生产 Skill Invocation 和 Evidence 引用。"],
      ["查看 Judge 结论", "独立 Judge 根据目标、Contract、Artifact、Evidence、时间和成本返回 pass、improve 或 fail，不会自动升级 Skill。"]
    ],
    checks: ["节点集合符合目标", "每个 Work Item 解析到带版本的 Skill", "Artifact 通过声明的 Contract", "Token、成本和实际工具已记录", "Judge 结论与生产过程分开保存"],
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
      <aside className="gtm-guide-note"><Route size={18} />{locale === "zh" ? "验收重点不是对话是否精彩，而是计划是否匹配目标、Skill 是否可追踪、Artifact 是否通过 Contract、Judge 是否独立。" : "Judge the Mission by objective-aligned nodes, traceable Skills, Contract-valid Artifacts, and an independent verdict, not by conversational polish."}</aside>
    </article>
  </main>;
}
