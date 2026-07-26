export type JsonObject = Record<string, unknown>;

export interface SessionListItem {
  id: string;
  message_count: number;
  preview: string;
  source?: string;
  started_at: number;
  title: string;
}

export interface TranscriptMessage {
  context?: string;
  name?: string;
  role: "assistant" | "system" | "tool" | "user";
  text?: string;
}

export interface SessionInfo {
  context_window?: number;
  cwd?: string;
  lazy?: boolean;
  model: string;
  model_id?: string;
  provider?: string;
  skills: Record<string, string[]>;
  tools: Record<string, string[]>;
  usage?: UsageSnapshot;
  version?: string;
}

export interface UsageSnapshot {
  calls?: number;
  context_max?: number;
  context_percent?: number;
  context_used?: number;
  cost_usd?: number;
  input?: number;
  output?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
}

export interface SessionCreateResult {
  session_id: string;
  info?: SessionInfo;
}

export interface SessionResumeResult extends SessionCreateResult {
  messages: TranscriptMessage[];
}

export type TurnEvent =
  | { type: "message.start"; payload?: { turn_id?: string } }
  | { type: "token.delta"; payload: { text: string } }
  | { type: "thinking.delta"; payload: { text: string } }
  | { type: "tool.start"; payload: { tool_call_id: string; name: string; arguments: JsonObject } }
  | { type: "tool.progress"; payload: { tool_call_id: string; preview: string } }
  | { type: "tool.complete"; payload: { tool_call_id: string; result_preview: string; truncated: boolean } }
  | { type: "message.complete"; payload: { turn_id?: string | null; usage?: UsageSnapshot } }
  | { type: "error"; payload: { code: number; message: string; reason?: string; detail?: string } }
  | { type: "cron.delivered"; payload: JsonObject };

export interface RpcNotification {
  method: string;
  params: JsonObject;
}

export interface ConfirmRequest {
  default: boolean;
  prompt: string;
  request_id: string;
}

export interface ClarifyRequest {
  choices?: string[];
  conversation_id?: string;
  question: string;
  request_id: string;
}

export interface ModelOptionProvider {
  authenticated: boolean;
  auth_type: string;
  is_current: boolean;
  models: string[];
  name: string;
  needs_api_base?: boolean;
  slug: string;
  warning: string;
}

export interface ModelOptionsResult {
  model: string;
  provider: string;
  providers: ModelOptionProvider[];
}

export interface CliResult {
  exit_code: number;
  stderr: string;
  stdout: string;
}

export interface SkillHubItem {
  id: string;
  skill_id: string;
  name: string;
  description: string;
  source: string;
  category: string;
  quality_score: number | null;
  tags: string[];
  source_url: string;
  github_star: number | null;
  license: string | null;
  install_count: number | null;
  download_url: string;
}

export interface SkillHubSearchResult {
  items: SkillHubItem[];
  total: number;
  page: number;
  limit: number;
}

export type GtmHostPlatform = "codex" | "claude_code" | "raven";
export type GtmMissionStatus = "draft" | "active" | "paused" | "completed" | "failed";
export type GtmWorkItemStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type GtmEvolutionStatus = "proposed" | "validated" | "canary" | "promoted" | "rejected" | "rolled_back";

export interface GtmHostIdentity {
  platform: GtmHostPlatform;
  label: string;
  session_ref?: string | null;
}

export interface GtmUsageTotals {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
}

export interface GtmWorkItem {
  id: string;
  role: string;
  label: string;
  task: string;
  model_tier: "fast" | "balanced" | "premium" | "judge" | "local";
  model: string;
  provider: string;
  status: GtmWorkItemStatus;
  plan_node_id?: string | null;
  skill_refs: string[];
  attempt: number;
  assigned_host?: GtmHostIdentity | null;
  summary?: string | null;
  usage: GtmUsageTotals;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface GtmArtifact {
  id: string;
  kind: string;
  title: string;
  summary: string;
  content: string;
  producer_worker_id?: string | null;
  evidence: string[];
  created_at: string;
}

export interface GtmEvaluationResult {
  id: string;
  evaluator: string;
  verdict: "pass" | "improve" | "fail";
  score_before?: number | null;
  score_after?: number | null;
  findings: string[];
  metrics: Record<string, number>;
  created_at: string;
}

export interface GtmEvolutionProposal {
  id: string;
  capability: string;
  from_version: string;
  to_version: string;
  hypothesis: string;
  evidence: string[];
  status: GtmEvolutionStatus;
  benchmark_delta?: number | null;
  created_at: string;
  updated_at: string;
}

export interface GtmHostHandoff {
  from_host: GtmHostIdentity;
  to_host: GtmHostIdentity;
  reason: string;
  at: string;
}

export interface GtmMissionEvent {
  id: string;
  type: string;
  actor: string;
  message: string;
  data: JsonObject;
  at: string;
}

export interface GtmMissionActivity {
  id: string;
  work_item_id: string;
  work_item_label: string;
  attempt: number;
  sequence: number;
  tool_name: string;
  status: "succeeded" | "failed";
  summary: string;
  target?: string | null;
  captured_at?: string | null;
  verified: boolean;
  bytes_written?: number | null;
}

export interface GtmMission {
  id: string;
  title: string;
  objective: string;
  brand: string;
  status: GtmMissionStatus;
  leader: GtmHostIdentity;
  work_items: GtmWorkItem[];
  artifacts: GtmArtifact[];
  evaluations: GtmEvaluationResult[];
  evolutions: GtmEvolutionProposal[];
  capabilities: Record<string, string>;
  handoffs: GtmHostHandoff[];
  events: GtmMissionEvent[];
  usage: GtmUsageTotals;
  metadata: JsonObject;
  created_at: string;
  updated_at: string;
}

export interface GtmWorkerTemplate {
  role: string;
  label: string;
  task: string;
  model_tier: "fast" | "balanced" | "premium" | "judge" | "local";
  artifact_kind: string;
  artifact_title: string;
}

export interface GtmMissionTemplate {
  id: string;
  name: string;
  name_zh: string;
  description: string;
  description_zh: string;
  capability: string;
  workers: GtmWorkerTemplate[];
}

export interface GtmEvidenceScreenshot {
  id: string;
  title: string;
  caption: string;
  scenario: "entry" | "creation" | "execution" | "recovery" | "delivery" | "evaluation";
  filename: string;
  mission_id?: string | null;
  source_url?: string | null;
  captured_at: string;
  order: number;
}
