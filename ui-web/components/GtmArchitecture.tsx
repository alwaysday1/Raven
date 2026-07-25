import {
  ArrowLeft,
  ArrowRight,
  BrainCircuit,
  CheckCircle2,
  CircleDollarSign,
  Clock3,
  Database,
  GitBranch,
  Layers3,
  Network,
  PackageCheck,
  RefreshCcw,
  Route,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Split,
  Target,
  Wrench,
  Workflow,
} from "lucide-react";
import Link from "next/link";

import { GtmArchitectureEvidenceGallery } from "@/components/GtmArchitectureEvidenceGallery";
import { GtmArchitectureMissionEvidence } from "@/components/GtmArchitectureMissionEvidence";

const harnessLayers = [
  {
    icon: BrainCircuit,
    title: "Context",
    label: "给对信息",
    text: "Mission、Task Capsule、历史 Artifact 与当前状态按角色隔离，只把完成任务所需的最小充分信息交给 Worker。",
  },
  {
    icon: Wrench,
    title: "Tools",
    label: "做真实动作",
    text: "网页、文件、搜索、代码与业务接口通过受控工具执行。结果写回系统，而不是停留在模型的口头描述里。",
  },
  {
    icon: ShieldCheck,
    title: "Constraints",
    label: "限定边界",
    text: "预算、工具权限、输出 Schema、证据要求和停止条件共同约束执行范围；尚未接入的审批能力不会被写成已完成。",
  },
  {
    icon: ScanSearch,
    title: "Verification",
    label: "独立验收",
    text: "Evaluator 只看原始目标、证据与最终 Artifact，不继承生产者的思考过程，避免错误沿协作链被放大。",
  },
  {
    icon: RefreshCcw,
    title: "Correction",
    label: "失败可恢复",
    text: "超时、低分、证据缺失或预算异常都会触发重试、重规划、降级或人工接管，而不是把失败包装成完成。",
  },
];

const orchestrationRules = [
  ["并行", "信息源互不依赖时并行执行，缩短等待时间。"],
  ["串行", "下游依赖上游 Artifact 时，以明确的输入输出协议串联。"],
  ["分流", "不同任务复杂度进入 fast、balanced、premium 计算层级。"],
  ["停止", "达到验收标准、预算上限或无新增信息时主动终止。"],
];

const evolutionRules = [
  "运行成功只产生 Candidate，不直接改写能力",
  "历史 Mission 回放验证是否稳定复现",
  "独立 Evaluator 与确定性检查共同把关",
  "Canary 对比成功率、成本、返工率和 Review Load",
  "通过后发布新版本，异常时一键回滚",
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
          <span><Network size={18} /> SELF-IMPROVING AGENT HARNESS</span>
          <h1><span>让模型能力</span><br /><span>稳定地变成</span><br /><em>可验证的真实成果</em></h1>
          <p>Raven 构建在 EverOS 之上。它把长期记忆、主动触发、技能与工具路由组合成完整 Harness，让每一次复杂任务都能被执行、验证、纠正并安全进化。</p>
          <div className="gtm-architecture-hero-actions">
            <Link href="/gtm/new">创建第一个任务 <ArrowRight size={16} /></Link>
            <a href="#system-map">查看完整链路</a>
          </div>
        </div>
        <div className="gtm-architecture-equation" aria-label="Raven 架构公式">
          <div className="gtm-architecture-brand-lockup"><span>RAVEN</span><small>AGENT</small></div>
          <small>生产级 Agent 公式</small>
          <strong>Model</strong>
          <span>+</span>
          <strong>Harness</strong>
          <i>=</i>
          <b>Reliable Outcome</b>
          <p>模型负责理解与生成，Raven 负责把能力约束在一条可执行、可观测、可恢复的结果链路中。</p>
        </div>
      </header>

      <section className="gtm-architecture-thesis">
        <span>设计判断</span>
        <blockquote>同一个模型，真正拉开产品差距的不是更长的提示词，而是模型之外的工程系统。</blockquote>
        <div>
          <article><CheckCircle2 /><strong>能执行</strong><p>调用真实工具，产出真实 Artifact。</p></article>
          <article><ShieldCheck /><strong>能证明</strong><p>证据、成本、状态与评估完整留痕。</p></article>
          <article><RefreshCcw /><strong>能变强</strong><p>只有通过验证的经验才能进入能力版本。</p></article>
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>01 / HARNESS</span>
          <h2>五层保障，让 Agent 从“会回答”走向“能交付”</h2>
          <p>上下文与工具提供能力，约束、验证与纠正提供可靠性。Raven 把这五层放进每一个 Mission 的生命周期。</p>
        </div>
        <div className="gtm-architecture-harness-grid">
          {harnessLayers.map((layer, index) => {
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

      <section className="gtm-foundation-section">
        <div className="gtm-architecture-section-heading">
          <span>02 / FOUNDATIONS</span>
          <h2>三层基础设施，让 Raven 记得住、主动做、找得到能力</h2>
          <p>Harness 不是一组静态提示词。EverOS Memory、Proactive Engine 和 Skill Hub / Tool Router 持续为 Mission 提供上下文、触发信号与可执行能力。</p>
        </div>
        <div className="gtm-foundation-grid">
          <article>
            <div><Database size={24} /><span>MEMORY FIRST</span></div>
            <h3>EverOS Memory</h3>
            <p>保存用户偏好、历史 Mission、Artifact 谱系和经过验证的能力经验，让任务跨会话保持连续。</p>
            <ul><li>长期用户上下文</li><li>任务与成果检索</li><li>能力版本记忆</li></ul>
          </article>
          <article>
            <div><Clock3 size={24} /><span>ALWAYS AWAKE</span></div>
            <h3>Proactive Engine</h3>
            <p>Runtime 已有日程与事件调度基础；当前 Mission 可由 Web 或 API 创建，并从持久化状态恢复，自动触发仍待正式接入。</p>
            <ul><li>Runtime Cron Scheduler</li><li>Mission Resume</li><li>Auto Trigger · NOT WIRED</li></ul>
          </article>
          <article>
            <div><Wrench size={24} /><span>ACTIVE DISCOVERY</span></div>
            <h3>Skill Hub & Tool Router</h3>
            <p>Planner 根据目标和预算主动检索 Skill、选择工具并分配模型，而不是把全部能力塞进同一份上下文。</p>
            <ul><li>Skill 检索与安装</li><li>工具权限与路由</li><li>模型层级选择</li></ul>
          </article>
        </div>
        <div className="gtm-foundation-runtime">
          <span>Web · API · Resume</span><ArrowRight size={16} /><strong>Mission Runtime</strong><ArrowRight size={16} /><span>Skill · Tool · Model</span><ArrowRight size={16} /><strong>Verified Artifact</strong><ArrowRight size={16} /><span>EverOS Memory</span>
        </div>
      </section>

      <section id="system-map">
        <div className="gtm-architecture-section-heading">
          <span>03 / SYSTEM MAP</span>
          <h2>从目标到能力版本的完整闭环</h2>
          <p>Planner 不套用固定流水线，而是根据目标、依赖、预算和验收标准动态生成执行图。每个节点都留下可追踪的输入、输出与状态。</p>
        </div>
        <div className="gtm-system-map">
          <div className="gtm-system-map-entry">
            <Target size={22} />
            <small>INPUT</small>
            <strong>Mission</strong>
            <p>目标 · 约束 · 预算 · 验收标准</p>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-planner">
            <Route size={22} />
            <small>PLAN</small>
            <strong>Mission Planner</strong>
            <p>拆解任务、判断依赖、选择角色和模型层级</p>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-workers">
            <div className="gtm-system-map-workers-title"><Split size={18} /><span>动态执行图</span><small>Task Capsule 隔离上下文</small></div>
            <div>
              <article><span>01</span><strong>市场信号</strong><small>fast · web tools</small></article>
              <article><span>02</span><strong>定位策略</strong><small>premium · evidence</small></article>
              <article><span>03</span><strong>内容资产</strong><small>balanced · schema</small></article>
            </div>
          </div>
          <ArrowRight className="gtm-system-map-arrow" />
          <div className="gtm-system-map-output">
            <PackageCheck size={22} />
            <small>OUTPUT</small>
            <strong>Artifact Graph</strong>
            <p>成果 · 证据 · 生产者 · 版本 · 成本</p>
          </div>
          <div className="gtm-system-map-gate">
            <ScanSearch size={22} />
            <div><small>INDEPENDENT GATE</small><strong>Evaluator</strong><p>通过 → 交付 / 不通过 → 纠正或重规划</p></div>
          </div>
          <div className="gtm-system-map-loop"><RefreshCcw size={18} /><span>Correction Loop</span></div>
          <div className="gtm-system-map-capability">
            <Sparkles size={22} />
            <div><small>LEARNING</small><strong>Capability Candidate</strong><p>等待离线回放、Canary 与版本发布</p></div>
          </div>
        </div>
      </section>

      <GtmArchitectureMissionEvidence />

      <section>
        <div className="gtm-architecture-section-heading">
          <span>04 / ORCHESTRATION</span>
          <h2>多 Agent 只在它能带来信息增益时出现</h2>
          <p>角色数量不是卖点。任务简单时，一个 Worker 完成；只有并行搜索、专业分工或独立验证能显著提高结果质量时，Planner 才增加 Worker。</p>
        </div>
        <div className="gtm-orchestration-layout">
          <div className="gtm-orchestration-visual">
            <div className="gtm-orchestration-core"><Workflow size={28} /><strong>Planner</strong><small>动态决定拓扑</small></div>
            <div className="gtm-orchestration-orbit orbit-one"><span>Research</span><small>新增事实</small></div>
            <div className="gtm-orchestration-orbit orbit-two"><span>Strategist</span><small>形成判断</small></div>
            <div className="gtm-orchestration-orbit orbit-three"><span>Producer</span><small>交付资产</small></div>
            <div className="gtm-orchestration-orbit orbit-four"><span>Evaluator</span><small>独立复核</small></div>
          </div>
          <div className="gtm-orchestration-rules">
            {orchestrationRules.map(([title, text], index) => <article key={title}>
              <span>0{index + 1}</span><div><h3>{title}</h3><p>{text}</p></div>
            </article>)}
          </div>
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>05 / PRODUCT</span>
          <h2>架构不是概念图，下面是实际网页与 Mission 的执行证据</h2>
          <p>用户从页面创建 Mission，在任务控制台观察执行，再由独立质量门决定交付和进化。截图来自本地运行中的 Raven Web，Mission ID、时间与来源页面均保留。</p>
        </div>
        <GtmArchitectureEvidenceGallery />
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>06 / OBSERVABILITY</span>
          <h2>每次执行都有一张可审计的结果账本</h2>
          <p>Raven 不用聊天记录代替进度。系统保存结构化状态，让用户知道发生了什么、为什么停止、花了多少资源，以及成果是否真的通过验证。</p>
        </div>
        <div className="gtm-observability-grid">
          <article><Clock3 /><span>执行状态</span><strong>running / blocked / completed</strong><p>阶段、重试、停止原因和下一步清晰可见。</p></article>
          <article><CircleDollarSign /><span>资源预算</span><strong>token / tool / time</strong><p>按 Worker 记录预算、消耗与剩余量。</p></article>
          <article><Database /><span>Artifact 谱系</span><strong>source / producer / evidence</strong><p>每个结论都能回到来源和生产过程。</p></article>
          <article><Layers3 /><span>质量指标</span><strong>score / review / rework</strong><p>不仅看完成率，也看人工审查与返工成本。</p></article>
        </div>
      </section>

      <section>
        <div className="gtm-architecture-section-heading">
          <span>07 / EVOLUTION</span>
          <h2>自进化不是“自动改自己”，而是受控的软件发布流程</h2>
          <p>生产轨迹提供学习信号，但不能直接修改运行中的能力。Raven 将经验变成候选版本，再经过隔离验证、灰度对比和可回滚发布。</p>
        </div>
        <div className="gtm-evolution-pipeline">
          <div className="gtm-evolution-track">
            <article><span>01</span><GitBranch /><strong>Candidate</strong><small>从问题与成功轨迹提取最小充分经验</small></article>
            <ArrowRight />
            <article><span>02</span><Database /><strong>Replay</strong><small>在历史 Mission 和封闭数据集上回放</small></article>
            <ArrowRight />
            <article><span>03</span><ScanSearch /><strong>Gate</strong><small>独立评估质量、成本、稳定性与风险</small></article>
            <ArrowRight />
            <article><span>04</span><Sparkles /><strong>Release</strong><small>Canary 发布新的能力版本</small></article>
          </div>
          <div className="gtm-evolution-rules">
            {evolutionRules.map((rule, index) => <p key={rule}><CheckCircle2 size={17} /><span><b>{index + 1}</b>{rule}</span></p>)}
          </div>
        </div>
      </section>

      <section className="gtm-architecture-final">
        <small>RAVEN PRODUCT THESIS</small>
        <h2>更强的模型会不断出现。<br />长期价值来自一套能驾驭模型、积累成果、验证改进的系统。</h2>
        <p>Raven 把一次性的智能，变成可持续运行、可审计交付、可安全升级的产品能力。</p>
        <Link href="/gtm/new">开始一个 Mission <ArrowRight size={17} /></Link>
      </section>
    </article>
  </main>;
}
