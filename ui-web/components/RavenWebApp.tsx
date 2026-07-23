"use client";

import {
  Bot,
  Boxes,
  Check,
  CircleStop,
  Cpu,
  FileText,
  GitBranch,
  History,
  Image as ImageIcon,
  LoaderCircle,
  MessageSquarePlus,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Pencil,
  RefreshCw,
  Send,
  Sparkles,
  Sun,
  Trash2,
  Volume2,
  Wrench,
  X
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import { FileWorkbench } from "./FileWorkbench";
import { MarkdownMessage } from "./MarkdownMessage";
import { SystemPanel } from "./SystemPanel";
import { WorkspaceExplorer } from "./WorkspaceExplorer";
import type {
  ClarifyRequest,
  CliResult,
  ConfirmRequest,
  ModelOptionsResult,
  RpcNotification,
  SessionInfo,
  SessionListItem,
  TranscriptMessage,
  TurnEvent
} from "@/lib/rpc/types";
import type { WorkspaceDirectoryResult, WorkspaceFileResult, WorkspaceResult } from "@/lib/workspace";

type ToolState = { id: string; name: string; preview?: string; status: "running" | "complete" };
type ChatMessage = TranscriptMessage & { id: string; thinking?: string; tools?: ToolState[] };
type Overview = {
  channels: CliResult;
  models: ModelOptionsResult;
  skills: CliResult;
  version: Record<string, unknown>;
};
type Interaction =
  | { kind: "confirm"; value: ConfirmRequest }
  | { kind: "clarify"; value: ClarifyRequest };

async function jsonRequest<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  const payload = (await response.json()) as T & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

function messageId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function sessionLabel(session: SessionListItem): string {
  return session.title || session.preview.slice(0, 48) || "New conversation";
}

function formatDate(timestamp: number): string {
  if (!timestamp) return "Just now";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(timestamp * 1000);
}

export function RavenWebApp() {
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [sessionId, setSessionId] = useState<string>();
  const [sessionInfo, setSessionInfo] = useState<SessionInfo>();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [hasStreamOutput, setHasStreamOutput] = useState(false);
  const [streamReady, setStreamReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [overview, setOverview] = useState<Overview>();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [rightMode, setRightMode] = useState<"files" | "system">("files");
  const [systemTab, setSystemTab] = useState<"models" | "skills" | "plugins">("models");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [workspace, setWorkspace] = useState<WorkspaceDirectoryResult>();
  const [openFiles, setOpenFiles] = useState<WorkspaceFileResult[]>([]);
  const [activeFilePath, setActiveFilePath] = useState<string>();
  const [branchesOpen, setBranchesOpen] = useState(false);
  const [interaction, setInteraction] = useState<Interaction>();
  const [clarifyAnswer, setClarifyAnswer] = useState("");
  const streamMessageId = useRef<string | undefined>(undefined);
  const eventSource = useRef<EventSource | undefined>(undefined);
  const messagesEnd = useRef<HTMLDivElement>(null);

  const refreshSessions = useCallback(async () => {
    const data = await jsonRequest<{ sessions: SessionListItem[] }>("/api/sessions");
    setSessions(data.sessions);
    return data.sessions;
  }, []);

  const openWorkspaceFile = useCallback(async (path: string) => {
    try {
      const result = await jsonRequest<WorkspaceResult>(`/api/workspace?path=${encodeURIComponent(path)}`);
      if (result.kind !== "file") return;
      setOpenFiles((current) => current.some((file) => file.path === result.path)
        ? current.map((file) => file.path === result.path ? result : file)
        : [...current, result]);
      setActiveFilePath(result.path);
      setRightMode("files");
      setRightOpen(true);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    }
  }, []);

  const closeWorkspaceFile = useCallback((path: string) => {
    setOpenFiles((current) => {
      const next = current.filter((file) => file.path !== path);
      setActiveFilePath((active) => active === path ? next.at(-1)?.path : active);
      return next;
    });
  }, []);

  const openSystemPanel = useCallback((tab: "models" | "skills" | "plugins" = "models") => {
    setSystemTab(tab);
    setRightMode("system");
    setRightOpen(true);
    setBranchesOpen(false);
  }, []);

  const openSession = useCallback(async (id: string) => {
    setLoading(true);
    setError(undefined);
    try {
      const result = await jsonRequest<{ session_id: string; info?: SessionInfo; messages: TranscriptMessage[] }>(
        `/api/sessions/${encodeURIComponent(id)}`
      );
      setSessionId(result.session_id);
      setStreamReady(false);
      setSessionInfo(result.info);
      setMessages(result.messages.map((message, index) => ({ ...message, id: `${result.session_id}-${index}` })));
      setBusy(false);
      setHasStreamOutput(false);
      streamMessageId.current = undefined;
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  const createSession = useCallback(async () => {
    setError(undefined);
    try {
      const result = await jsonRequest<{ session_id: string; info?: SessionInfo }>("/api/sessions", { method: "POST" });
      setSessionId(result.session_id);
      setStreamReady(false);
      setSessionInfo(result.info);
      setMessages([]);
      setBusy(false);
      setHasStreamOutput(false);
      streamMessageId.current = undefined;
      setSessions((current) => [
        { id: result.session_id, message_count: 0, preview: "", started_at: Date.now() / 1000, title: "" },
        ...current.filter((session) => session.id !== result.session_id)
      ]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      try {
        const [sessionData, info, workspaceData] = await Promise.all([
          jsonRequest<{ sessions: SessionListItem[] }>("/api/sessions"),
          jsonRequest<Overview>("/api/overview"),
          jsonRequest<WorkspaceResult>("/api/workspace?path=")
        ]);
        if (!active) return;
        setSessions(sessionData.sessions);
        setOverview(info);
        if (workspaceData.kind === "directory") setWorkspace(workspaceData);
        if (sessionData.sessions[0]) {
          const id = sessionData.sessions[0].id;
          const result = await jsonRequest<{ session_id: string; info?: SessionInfo; messages: TranscriptMessage[] }>(
            `/api/sessions/${encodeURIComponent(id)}`
          );
          if (!active) return;
          setSessionId(result.session_id);
          setSessionInfo(result.info);
          setMessages(result.messages.map((message, index) => ({ ...message, id: `${result.session_id}-${index}` })));
        } else {
          const result = await jsonRequest<{ session_id: string; info?: SessionInfo }>("/api/sessions", { method: "POST" });
          if (!active) return;
          setSessionId(result.session_id);
          setSessionInfo(result.info);
          setSessions([{ id: result.session_id, message_count: 0, preview: "", started_at: Date.now() / 1000, title: "" }]);
        }
      } catch (requestError) {
        if (!active) return;
        setError(requestError instanceof Error ? requestError.message : String(requestError));
      } finally {
        if (active) setLoading(false);
      }
    };
    void bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const updateStreamingMessage = useCallback((change: (message: ChatMessage) => ChatMessage) => {
    setHasStreamOutput(true);
    const id = streamMessageId.current ?? messageId("assistant");
    streamMessageId.current = id;
    setMessages((current) => {
      const index = current.findIndex((message) => message.id === id);
      if (index < 0) return [...current, change({ id, role: "assistant", text: "" })];
      const next = [...current];
      next[index] = change(next[index]);
      return next;
    });
  }, []);

  const handleNotification = useCallback((notification: RpcNotification) => {
    if (notification.method === "confirm.request") {
      setInteraction({ kind: "confirm", value: notification.params as unknown as ConfirmRequest });
    }
    if (notification.method === "clarify.request") {
      setClarifyAnswer("");
      setInteraction({ kind: "clarify", value: notification.params as unknown as ClarifyRequest });
    }
  }, []);

  const handleTurnEvent = useCallback((event: TurnEvent | { type: "notification"; payload: RpcNotification }) => {
    if (event.type === "notification") {
      handleNotification(event.payload);
    } else if (event.type === "message.start") {
      setBusy(true);
      setHasStreamOutput(false);
      streamMessageId.current = messageId("assistant");
    } else if (event.type === "token.delta") {
      updateStreamingMessage((message) => ({ ...message, text: `${message.text ?? ""}${event.payload.text}` }));
    } else if (event.type === "thinking.delta") {
      updateStreamingMessage((message) => ({ ...message, thinking: `${message.thinking ?? ""}${event.payload.text}` }));
    } else if (event.type === "tool.start") {
      updateStreamingMessage((message) => ({
        ...message,
        tools: [...(message.tools ?? []), { id: event.payload.tool_call_id, name: event.payload.name, status: "running" }]
      }));
    } else if (event.type === "tool.progress" || event.type === "tool.complete") {
      const toolId = event.payload.tool_call_id;
      const preview = "preview" in event.payload ? event.payload.preview : event.payload.result_preview;
      updateStreamingMessage((message) => ({
        ...message,
        tools: (message.tools ?? []).map((tool) => tool.id === toolId
          ? { ...tool, preview, status: event.type === "tool.complete" ? "complete" : "running" }
          : tool)
      }));
    } else if (event.type === "message.complete") {
      setBusy(false);
      setHasStreamOutput(false);
      if (event.payload.usage) {
        setSessionInfo((current) => current ? { ...current, usage: event.payload.usage } : current);
      }
      streamMessageId.current = undefined;
      void refreshSessions();
    } else if (event.type === "error") {
      setBusy(false);
      setHasStreamOutput(false);
      setError(event.payload.detail || event.payload.message);
      streamMessageId.current = undefined;
    }
  }, [handleNotification, refreshSessions, updateStreamingMessage]);

  useEffect(() => {
    eventSource.current?.close();
    if (!sessionId) return;
    const source = new EventSource(`/api/sessions/${encodeURIComponent(sessionId)}/events`);
    source.onopen = () => setStreamReady(true);
    source.onmessage = (message) => {
      try {
        handleTurnEvent(JSON.parse(message.data) as TurnEvent | { type: "notification"; payload: RpcNotification });
      } catch {
        setError("Raven returned an invalid event frame.");
      }
    };
    source.onerror = () => {
      setStreamReady(false);
      if (source.readyState === EventSource.CLOSED) setError("The Raven event stream disconnected.");
    };
    eventSource.current = source;
    return () => source.close();
  }, [handleTurnEvent, sessionId]);

  useEffect(() => {
    messagesEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const sendMessage = async (event: FormEvent) => {
    event.preventDefault();
    const content = draft.trim();
    if (!content || !sessionId || busy || !streamReady) return;
    setDraft("");
    setError(undefined);
    setMessages((current) => [...current, { id: messageId("user"), role: "user", text: content }]);
    try {
      await jsonRequest(`/api/sessions/${encodeURIComponent(sessionId)}/messages`, {
        body: JSON.stringify({ content }),
        headers: { "Content-Type": "application/json" },
        method: "POST"
      });
      setBusy(true);
    } catch (requestError) {
      setBusy(false);
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    }
  };

  const cancelTurn = async () => {
    if (!sessionId) return;
    await jsonRequest(`/api/sessions/${encodeURIComponent(sessionId)}/cancel`, { method: "POST" });
    setBusy(false);
    setHasStreamOutput(false);
  };

  const deleteSession = async (id: string) => {
    if (!window.confirm("Delete this conversation?")) return;
    await jsonRequest(`/api/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
    const remaining = sessions.filter((session) => session.id !== id);
    setSessions(remaining);
    if (id === sessionId) {
      if (remaining[0]) await openSession(remaining[0].id);
      else await createSession();
    }
  };

  const renameSession = async (session: SessionListItem) => {
    const title = window.prompt("Conversation title", sessionLabel(session))?.trim();
    if (!title) return;
    await jsonRequest(`/api/sessions/${encodeURIComponent(session.id)}/title`, {
      body: JSON.stringify({ title }), headers: { "Content-Type": "application/json" }, method: "PATCH"
    });
    setSessions((current) => current.map((item) => item.id === session.id ? { ...item, title } : item));
  };

  const branchCurrentSession = async () => {
    if (!sessionId) return;
    setError(undefined);
    try {
      const result = await jsonRequest<{ session_id: string | null }>(`/api/sessions/${encodeURIComponent(sessionId)}/branch`, { method: "POST" });
      if (!result.session_id) {
        setError("Add at least one message before creating a branch.");
        return;
      }
      await refreshSessions();
      await openSession(result.session_id);
      setBranchesOpen(false);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    }
  };

  const respondToInteraction = async (answer: boolean | string) => {
    if (!interaction) return;
    await jsonRequest("/api/interactions", {
      body: JSON.stringify({
        answer,
        method: interaction.kind === "confirm" ? "confirm.respond" : "clarify.respond",
        request_id: interaction.value.request_id
      }),
      headers: { "Content-Type": "application/json" }, method: "POST"
    });
    setInteraction(undefined);
    setClarifyAnswer("");
  };

  const currentSession = sessions.find((session) => session.id === sessionId);
  const usage = sessionInfo?.usage;
  const displayRoot = workspace?.root.replace(/^\/Users\/[^/]+/, "~") ?? "Opening workspace...";

  return (
    <main className={`app-shell theme-${theme} ${sidebarOpen ? "with-sidebar" : ""} ${rightOpen ? "with-right-panel" : ""}`}>
      {sidebarOpen && <aside className="session-rail">
        <div className="sidebar-topline">
          <div className="brand"><span className="brand-mark"><Sparkles size={14} /></span><span>Raven Web</span></div>
          <div className="sidebar-actions">
            <button className="new-chat" onClick={() => void createSession()} type="button"><MessageSquarePlus size={16} /> New</button>
            <button aria-label="Refresh conversations" onClick={() => void refreshSessions()} title="Refresh conversations" type="button"><RefreshCw size={16} /></button>
          </div>
        </div>
        <div className="workspace-root" title={workspace?.root}><span>{displayRoot}</span></div>
        <button className="repo-scope" type="button"><GitBranch size={13} /> Workspace root only</button>
        <nav className="session-list" aria-label="Conversations">
          {sessions.map((session) => (
            <div className={`session-item ${session.id === sessionId ? "active" : ""}`} key={session.id}>
              <button className="session-open" onClick={() => void openSession(session.id)} type="button">
                <span className="session-copy"><strong>{sessionLabel(session)}</strong><small>{formatDate(session.started_at)} · {session.message_count} msgs</small></span>
              </button>
              <span className="session-actions">
                <button aria-label={`Rename ${sessionLabel(session)}`} onClick={() => void renameSession(session)} type="button"><Pencil size={13} /></button>
                <button aria-label={`Delete ${sessionLabel(session)}`} onClick={() => void deleteSession(session.id)} type="button"><Trash2 size={13} /></button>
              </span>
            </div>
          ))}
        </nav>
        {workspace ? <WorkspaceExplorer initialDirectory={workspace} onOpenFile={(path) => void openWorkspaceFile(path)} /> : <section className="explorer-pane"><div className="explorer-header"><span>Explorer</span></div><div className="explorer-tree"><p>Loading files...</p></div></section>}
        <nav className="sidebar-footer" aria-label="Raven configuration">
          <button onClick={() => openSystemPanel("models")} type="button"><Boxes size={16} /> Models</button>
          <button onClick={() => openSystemPanel("skills")} type="button"><Sparkles size={16} /> Skills</button>
          <button onClick={() => openSystemPanel("plugins")} type="button"><Wrench size={16} /> Plugins</button>
        </nav>
      </aside>}

      <section className="chat-panel">
        <header className="topbar">
          <div className="topbar-leading">
            <button className="toolbar-icon" onClick={() => setSidebarOpen((value) => !value)} aria-label="Toggle sidebar" type="button">{sidebarOpen ? <PanelLeftClose size={17} /> : <PanelLeftOpen size={17} />}</button>
            <button className="toolbar-icon" onClick={() => setTheme((value) => value === "light" ? "dark" : "light")} aria-label="Toggle theme" type="button">{theme === "light" ? <Moon size={17} /> : <Sun size={17} />}</button>
          </div>
          <nav className="task-toolbar" aria-label="Task actions">
            <button onClick={() => setSidebarOpen(true)} type="button"><History size={15} /> Full history</button>
            <button disabled={!currentSession} onClick={() => currentSession && void renameSession(currentSession)} type="button"><Pencil size={14} /> Generate title</button>
            <button className={branchesOpen ? "active" : ""} onClick={() => setBranchesOpen((value) => !value)} type="button"><GitBranch size={15} /> Branches</button>
            <button className={rightMode === "system" && rightOpen ? "active" : ""} onClick={() => openSystemPanel("models")} type="button"><FileText size={15} /> System</button>
          </nav>
          <button className="toolbar-icon topbar-right" onClick={() => setRightOpen((value) => !value)} aria-label="Toggle right panel" type="button">{rightOpen ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}</button>
        </header>
        {branchesOpen && <div className="branches-popover">
          <strong>Conversation branches</strong>
          <p>Create a new session carrying the current transcript.</p>
          <button disabled={!messages.length || busy} onClick={() => void branchCurrentSession()} type="button"><GitBranch size={14} /> Branch current session</button>
        </div>}
        <div className="message-scroll">
          {loading ? <div className="center-state"><LoaderCircle className="spin" size={24} /><span>Opening Raven…</span></div>
            : messages.length === 0 ? <div className="empty-state"><div className="empty-wordmark"><Bot size={26} /><span>Raven Web</span></div><p><span>web v{String(overview?.version.version ?? sessionInfo?.version ?? "dev")}</span><span>raven v{sessionInfo?.version ?? "dev"}</span></p></div>
              : messages.map((message) => <article className={`message ${message.role}`} key={message.id}>
                <div className="message-avatar">{message.role === "user" ? "Y" : <Sparkles size={15} />}</div>
                <div className="message-body">
                  <div className="message-author">{message.role === "user" ? "You" : message.role === "assistant" ? "Raven" : message.name ?? message.role}</div>
                  {message.thinking && <details className="thinking"><summary>Reasoning</summary><pre>{message.thinking}</pre></details>}
                  {(message.tools ?? []).map((tool) => <div className={`tool-row ${tool.status}`} key={tool.id}><Wrench size={14} /><span><strong>{tool.name}</strong>{tool.preview && <small>{tool.preview}</small>}</span>{tool.status === "running" ? <LoaderCircle className="spin" size={14} /> : <Check size={14} />}</div>)}
                  {message.text && <div className="markdown"><MarkdownMessage>{message.text}</MarkdownMessage></div>}
                </div>
              </article>)}
          {busy && !hasStreamOutput && <div className="thinking-line"><span /><span /><span /></div>}
          <div ref={messagesEnd} />
        </div>
        {error && <div className="error-banner"><span>{error}</span><button onClick={() => setError(undefined)}><X size={14} /></button></div>}
        <form className="composer-wrap" onSubmit={sendMessage}>
          <div className="composer">
            <textarea aria-label="Message Raven" onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} placeholder="Message... Type / for commands, @ for files" rows={2} value={draft} />
            {busy ? <button className="send-button stop" onClick={() => void cancelTurn()} type="button" aria-label="Stop"><CircleStop size={18} /></button>
              : <button className="send-button" disabled={!draft.trim() || !sessionId || !streamReady} type="submit" aria-label="Send"><Send size={17} /></button>}
          </div>
          <div className="composer-controls">
            <button aria-label="Attach image" type="button"><ImageIcon size={15} /></button>
            <span><Cpu size={14} /> {sessionInfo?.model ?? overview?.models.model ?? "Raven model"}</span>
            <span><Sparkles size={14} /> auto</span>
            <span><Wrench size={14} /> default</span>
            <span><Boxes size={14} /> {usage?.context_percent ?? 0}% context</span>
            <button aria-label="Toggle sound" type="button"><Volume2 size={14} /></button>
          </div>
        </form>
      </section>

      {rightOpen && (rightMode === "files"
        ? <FileWorkbench activePath={activeFilePath} files={openFiles} onClose={closeWorkspaceFile} onClosePanel={() => setRightOpen(false)} onSelect={setActiveFilePath} />
        : <SystemPanel key={systemTab} initialTab={systemTab} onClose={() => setRightOpen(false)} overview={overview} sessionInfo={sessionInfo} />)}

      {interaction && <div className="modal-backdrop" role="presentation"><section className="interaction-modal" role="dialog" aria-modal="true" aria-labelledby="interaction-title">
        <span className="modal-icon"><Sparkles size={20} /></span><h2 id="interaction-title">Raven needs your input</h2><p>{interaction.kind === "confirm" ? interaction.value.prompt : interaction.value.question}</p>
        {interaction.kind === "clarify" && <><div className="choice-list">{interaction.value.choices?.map((choice) => <button key={choice} onClick={() => setClarifyAnswer(choice)} className={clarifyAnswer === choice ? "selected" : ""}>{choice}</button>)}</div><input value={clarifyAnswer} onChange={(event) => setClarifyAnswer(event.target.value)} placeholder="Type your answer" autoFocus /></>}
        <div className="modal-actions">{interaction.kind === "confirm" ? <><button className="secondary" onClick={() => void respondToInteraction(false)}>No</button><button className="primary" onClick={() => void respondToInteraction(true)}>Yes</button></>
          : <><button className="secondary" onClick={() => void respondToInteraction("")}>Skip</button><button className="primary" disabled={!clarifyAnswer.trim()} onClick={() => void respondToInteraction(clarifyAnswer.trim())}>Continue</button></>}</div>
      </section></div>}
    </main>
  );
}
