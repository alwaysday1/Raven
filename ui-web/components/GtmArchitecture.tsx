import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Braces,
  Database,
  FileCheck2,
  Fingerprint,
  Layers3,
  Network,
  PackageCheck,
  Route,
  ScanSearch,
  ShieldAlert,
  ShieldCheck,
  Target,
  Wrench,
  Workflow,
} from "lucide-react";
import Link from "next/link";

import { GtmArchitectureEvidenceGallery } from "@/components/GtmArchitectureEvidenceGallery";
import { GtmArchitectureMissionEvidence } from "@/components/GtmArchitectureMissionEvidence";

const runtimeLayers = [
  {
    icon: Route,
    label: "COMPILE",
    title: "Mission Plan",
    text: "MissionPlanner 根据目标、触发词和候选 Skill 编译节点与依赖。定位任务生成 4 个节点，SEO 任务生成 5 个，完整发布任务生成 6 个。",
  },
  {
    icon: BookOpenCheck,
    label: "RESOLVE",
    title: "Skill Descriptor",
    text: "每个 Plan Node 在执行时解析真实 SKILL.md，固定 qualified id、版本、内容 digest、信任状态、工具要求与完整方法正文。",
  },
  {
    icon: Fingerprint,
    label: "TRACE",
    title: "Skill Invocation",
    text: "每次执行单独记账：Skill、Host、模型、Provider、实际调用工具、输入输出 Artifact、Token、成本与结果全部可追踪。",
  },
  {
    icon: FileCheck2,
    label: "VALIDATE",
    title: "Artifact Contract",
    text: "产物按声明式 Contract 验收章节、证据、长度和结构。首次不合格只允许一次受限 repair，不把格式缺失包装成完成。",
  },
  {
    icon: ShieldCheck,
    label: "JUDGE",
    title: "Independent Judge",
    text: "Judge 只接收目标、Contract、Artifact、Evidence、确定性校验结果、时间和成本，看不到生产 Agent 的推理过程。",
  },
];

const skillCatalog = [
  {
    id: "local/gtm-market-signals@1.0.0",
    title: "Market Signals",
    text: "收集市场信号、受众痛点、替代方案与可复查来源。",
    meta: ["market_signal_report", "fast", "market_signal_search"],
  },
  {
    id: "local/gtm-positioning@1.0.0",
    title: "Positioning",
    text: "把证据转成目标人群、差异化定位、价值主张和消息层级。",
    meta: ["positioning_brief", "premium", "no tools"],
  },
  {
    id: "local/gtm-strategy-review@1.0.0",
    title: "Strategy Review",
    text: "在下游执行前攻击关键假设，形成强制经过的中途策略门。",
    meta: ["strategy_review", "judge", "subagent"],
  },
  {
    id: "local/gtm-content-plan@1.0.0",
    title: "Content Plan",
    text: "生成内容日历、SEO/GEO 资产、Owner、指标与停止阈值。",
    meta: ["content_plan", "balanced", "optional"],
  },
  {
    id: "local/gtm-campaign-plan@1.0.0",
    title: "Campaign Plan",
    text: "生成 14 天发布节奏、PR/KOL、Outbound、SEO/CRO 实验与停止标准。",
    meta: ["campaign_plan", "balanced", "optional"],
  },
  {
    id: "local/gtm-deliverable-judge@1.0.0",
    title: "Deliverable Judge",
    text: "独立判断任务目标是否真正完成，并输出 pass、improve 或 fail。",
    meta: ["launch_evaluation", "judge", "required"],
  },
];

const planExamples = [
  ["4 nodes", "定位", "market signals → positioning → strategy review → evaluation"],
  ["5 nodes", "内容 / SEO", "在必选节点之间加入 content"],
  ["6 nodes", "完整 14 天发布", "content 与 campaign 同时进入执行图"],
];

const runtimeBoundaries = [
  ["串行执行", "当前 Runner 按拓扑顺序串行运行 Plan Node；DAG 表达了依赖，但 Stage 1 没有并行调度。"],
  ["社区 Skill 未证明", "PinnedSkill、digest 校验和 fallback 机制已经存在，但 Hub endpoint 未配置，PINNED_SKILLS 当前为空。"],
  ["预算只记录", "max_cost_usd 会被携带和展示，但尚未作为停止执行或审批高风险操作的硬门。"],
  ["暂停尚未接线", "MissionStatus 保留 paused 状态，Web 也能显示，但当前没有命令或接口真正设置暂停。"],
  ["前端缺少测试框架", "页面由 TypeScript、Next.js build 和真实 DOM 验证保护，尚无独立的组件测试 harness。"],
  ["工具定义仍有残余窗口", "重叠 Turn 会看到 mission-scoped 工具定义，但未授权调用会被拒绝且不会写入 Evidence。"],
];

export function GtmArchitecture() {
  return <main className="gtm-architecture-shell" lang="zh-CN">
    <header className="gtm-guide-topbar">
      <Link href="/gtm"><ArrowLeft size={16} /> 返回任务控制台</Link>
      <nav>
        <Link href="/gtm/guide">操作手册</Link>
        <Link href="/gtm/new">新建任务</Link>
      </nav>
    </header>

    <article className="gtm-architecture-document">
      <header className="gtm-architecture-hero">
        <div className="gtm-architecture-hero-copy">
          <span><Network size={18} /> SKILL-FIRST MISSION RUNTIME</span>
          <h1><span>目标不是交给</span><br /><span>固定团队，</span><br /><em>而是编译成 Skill 执行图</em></h1>
          <p>Raven 把 GTM 方法论放进标准 SKILL.md。MissionPlanner 只选择目标真正需要的 Plan Node，Runner 在执行时解析 Skill、固定 digest、验证 Artifact，并把每次调用写入可审计账本。</p>
          <div className="gtm-architecture-hero-actions">
            <Link href="/gtm/new">创建 Skill-first Mission <ArrowRight size={16} /></Link>
            <a href="#runtime-map">查看真实执行链</a>
          </div>
        </div>
        <div className="gtm-architecture-equation" aria-label="Skill-first Mission Runtime 公式">
          <div className="gtm-architecture-brand-lockup"><span>SKILL</span><small>FIRST</small></div>
          <small>当前已落地的执行公式</small>
          <strong>Objective</strong>
          <span>→ Mission Plan →</span>
          <strong>SKILL.md</strong>
          <i>→</i>
          <b>Verified Artifact</b>
          <p>Agent 是临时执行载体，Skill 是可版本化能力，Artifact 是交付事实，Invocation 是可复查证据。</p>
        </div>
      </header>

      <section className="gtm-architecture-thesis">
        <span>核心变化</span>
        <blockquote>不再让固定 Worker 背诵 Python Prompt，而是让目标选择 Skill，让每次 Skill 执行留下证据。</blockquote>
        <div>
          <article><Workflow /><strong>按目标编译</strong><p>4 / 5 / 6 个节点由目标文本和 Recipe 决定。</p></article>
          <article><Fingerprint /><strong>按调用溯源</strong><p>Artifact 可以回到 Skill 版本、digest、工具和成本。</p></article>
          <article><ShieldCheck /><strong>按契约验收</strong><p>确定性 Validator 与独立 Judge 共同阻止假通过。</p></article>
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>01 / RUNTIME CONTRACT</span>
          <h2>五个结构化对象，替代一条写死的 Worker 流水线</h2>
          <p>Recipe 声明候选能力，Mission Plan 固定本次节点，Work Item 承载执行状态；Skill Invocation 和 Artifact Contract 让方法、过程与结果能够分别演进。</p>
        </div>
        <div className="gtm-architecture-harness-grid">
          {runtimeLayers.map((layer, index) => {
            const Icon = layer.icon;
            return <article key={layer.title}>
              <div><span>0{index + 1}</span><Icon size={20} /></div>
              <small>{layer.label}</small>
              <h3>{layer.title}</h3>
              <p>{layer.text}</p>
            </article>;
          })}
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>02 / FIRST-PARTY SKILLS</span>
          <h2>六个 SKILL.md 承载 GTM 方法论</h2>
          <p>改方法只需要发布新的 Skill 内容或版本。Runner 不包含 Artifact kind 对应的业务 Prompt，也不会因为新增 Skill 而修改执行框架。</p>
        </div>
        <div className="gtm-foundation-grid gtm-skill-library-grid">
          {skillCatalog.map((skill) => <article key={skill.id}>
            <div><Braces size={24} /><span>SKILL.md</span></div>
            <code>{skill.id}</code>
            <h3>{skill.title}</h3>
            <p>{skill.text}</p>
            <ul>{skill.meta.map((item) => <li key={item}>{item}</li>)}</ul>
          </article>)}
        </div>
      </section>

      <section id="runtime-map">
        <div className="gtm-architecture-section-heading">
          <span>03 / DYNAMIC PLAN</span>
          <h2>目标决定节点，依赖决定顺序</h2>
          <p>四个节点恒定执行。目标包含 content、SEO、GEO、blog、内容或文章时加入 Content；包含 launch、campaign、14、outbound、PR、推广、发布或计划时加入 Campaign。</p>
        </div>
        <div className="gtm-system-map">
          <div className="gtm-system-map-entry">
            <Target size={22} />
            <small>INPUT</small>
            <strong>Mission Objective</strong>
            <p>目标文本 · Provider 配置 · Runtime 预算</p>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-planner">
            <Route size={22} />
            <small>COMPILE</small>
            <strong>Mission Planner</strong>
            <p>Recipe · 触发词 · Skill 解析 · selection_reason</p>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-nodes">
            <div className="gtm-system-map-nodes-title"><Layers3 size={18} /><span>Skill-backed Plan Nodes</span><small>按拓扑顺序串行执行</small></div>
            <div>
              <article><span>01</span><strong>Market Signals</strong><small>required · read tools</small></article>
              <article><span>02</span><strong>Positioning</strong><small>required · premium</small></article>
              <article><span>03</span><strong>Strategy Review</strong><small>required · judge</small></article>
              <article><span>04</span><strong>Content / Campaign</strong><small>optional · objective-triggered</small></article>
              <article><span>05</span><strong>Evaluation</strong><small>required · independent</small></article>
            </div>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-output">
            <PackageCheck size={22} />
            <small>OUTPUT</small>
            <strong>Verified Artifacts</strong>
            <p>Contract 状态 · Evidence · producer_invocation_id</p>
          </div>
          <div className="gtm-system-map-gate">
            <FileCheck2 size={22} />
            <div><small>DETERMINISTIC GATE</small><strong>Artifact Contract</strong><p>不合格 → 一次受限 repair</p></div>
          </div>
          <div className="gtm-system-map-loop"><Workflow size={18} /><span>Topological serial execution</span></div>
          <div className="gtm-system-map-capability">
            <ScanSearch size={22} />
            <div><small>INDEPENDENT GATE</small><strong>Deliverable Judge</strong><p>pass / improve / fail</p></div>
          </div>
        </div>
        <div className="gtm-orchestration-rules gtm-plan-examples">
          {planExamples.map(([count, objective, flow], index) => <article key={count}>
            <span>0{index + 1}</span><div><h3>{count} · {objective}</h3><p>{flow}</p></div>
          </article>)}
        </div>
      </section>

      <GtmArchitectureMissionEvidence />

      <section>
        <div className="gtm-architecture-section-heading">
          <span>04 / TRACEABILITY</span>
          <h2>页面展示的是执行事实，不是角色设定</h2>
          <p>节点卡片、Artifact 和评估都读取同一条 Mission 账本。重试不会覆盖前一次调用，成本和 Token 按 Invocation 累积。</p>
        </div>
        <div className="gtm-observability-grid">
          <article><BookOpenCheck /><span>Skill Descriptor</span><strong>id / version / digest</strong><p>证明本次执行使用了哪一份能力内容，而不是只记录一个展示名称。</p></article>
          <article><Wrench /><span>Skill Invocation</span><strong>host / model / tools</strong><p>工具列表来自真实调用事件，失败尝试的 Token 和成本同样进入账本。</p></article>
          <article><Database /><span>Artifact Lineage</span><strong>input / producer / evidence</strong><p>每个 Artifact 保留输入成果、生产 Invocation 和外部 Evidence 引用。</p></article>
          <article><ShieldCheck /><span>Independent Judge</span><strong>contract / verdict / review load</strong><p>缺必需交付物强制 fail，生产 Agent 不能通过提示词让 Judge 改口。</p></article>
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>05 / PRODUCT EVIDENCE</span>
          <h2>用真实 Mission 和页面状态证明执行链</h2>
          <p>架构页直接读取本地 Mission 账本和截图清单。没有 Mission 或截图时明确显示空状态，不用静态演示数据冒充运行结果。</p>
        </div>
        <GtmArchitectureEvidenceGallery />
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>06 / STAGE 1 BOUNDARIES</span>
          <h2>已经交付什么，也明确没有交付什么</h2>
          <p>Skill-first Stage 1 证明了动态计划、运行时 Skill 解析、Artifact Contract、Invocation 溯源和独立 Judge。以下能力仍是后续工作。</p>
        </div>
        <div className="gtm-skill-boundary-grid">
          {runtimeBoundaries.map(([title, text]) => <article key={title}>
            <ShieldAlert size={20} />
            <div><h3>{title}</h3><p>{text}</p></div>
          </article>)}
        </div>
      </section>

      <section className="gtm-architecture-final">
        <small>SKILL-FIRST PRODUCT THESIS</small>
        <h2>Skill 定义能力，Plan 定义协作，Artifact 承载结果，Invocation 保存证据，Judge 控制质量。</h2>
        <p>Raven 不靠更多 Agent 制造复杂度，而是让每个执行节点拥有可版本化方法、明确输入输出和可复查结果。</p>
        <Link href="/gtm/new">创建一个完整 14 天发布 Mission <ArrowRight size={17} /></Link>
      </section>
    </article>
  </main>;
}
