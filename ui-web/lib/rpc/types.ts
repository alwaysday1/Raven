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
