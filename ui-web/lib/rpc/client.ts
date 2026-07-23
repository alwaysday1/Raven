import { createConnection, type Socket } from "node:net";

import type { JsonObject, RpcNotification, TurnEvent } from "./types";

const MAX_FRAME_BYTES = 1024 * 1024;

type PendingCall = {
  reject: (error: Error) => void;
  resolve: (value: unknown) => void;
};

type EventListener = (event: TurnEvent) => void;
type NotificationListener = (notification: RpcNotification) => void;

class RavenRpcClient {
  private readonly socket: Socket;
  private readonly readyPromise: Promise<void>;
  private readonly pending = new Map<number, PendingCall>();
  private readonly subscriptions = new Map<string, Set<EventListener>>();
  private readonly notificationListeners = new Set<NotificationListener>();
  private buffer = "";
  private nextId = 1;
  private closed = false;

  constructor(target: string, token?: string) {
    const tcp = /^(.+):(\d+)$/.exec(target);
    this.socket = tcp
      ? createConnection({ host: tcp[1], port: Number(tcp[2]) })
      : createConnection(target);
    this.socket.setEncoding("utf8");
    this.readyPromise = new Promise((resolve, reject) => {
      this.socket.once("connect", () => {
        if (token) {
          this.socket.write(`${token}\n`);
        }
        resolve();
      });
      this.socket.once("error", reject);
    });
    this.socket.on("data", (chunk) => this.consume(String(chunk)));
    this.socket.on("error", (error) => this.fail(error));
    this.socket.on("close", () => this.fail(new Error("Raven RPC connection closed")));
  }

  ready(): Promise<void> {
    return this.readyPromise;
  }

  async rpc<Result>(method: string, params: JsonObject = {}): Promise<Result> {
    if (this.closed) {
      throw new Error("Raven RPC client is closed");
    }
    await this.ready();
    const id = this.nextId++;
    const response = new Promise<Result>((resolve, reject) => {
      this.pending.set(id, { resolve: (value) => resolve(value as Result), reject });
    });
    this.socket.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
    return response;
  }

  async subscribe(sessionKey: string, listener: EventListener): Promise<() => Promise<void>> {
    const result = await this.rpc<{ subscription_id: string }>("turn.subscribe", {
      session_key: sessionKey
    });
    const listeners = this.subscriptions.get(result.subscription_id) ?? new Set<EventListener>();
    listeners.add(listener);
    this.subscriptions.set(result.subscription_id, listeners);
    return async () => {
      listeners.delete(listener);
      if (listeners.size === 0) {
        this.subscriptions.delete(result.subscription_id);
        await this.rpc("turn.unsubscribe", { subscription_id: result.subscription_id }).catch(() => undefined);
      }
    };
  }

  onNotification(listener: NotificationListener): () => void {
    this.notificationListeners.add(listener);
    return () => this.notificationListeners.delete(listener);
  }

  private consume(chunk: string): void {
    this.buffer += chunk;
    if (this.buffer.length > MAX_FRAME_BYTES * 2) {
      this.fail(new Error("Raven RPC frame limit exceeded"));
      this.socket.destroy();
      return;
    }
    let newline = this.buffer.indexOf("\n");
    while (newline >= 0) {
      const line = this.buffer.slice(0, newline).trim();
      this.buffer = this.buffer.slice(newline + 1);
      if (line) {
        this.handleFrame(line);
      }
      newline = this.buffer.indexOf("\n");
    }
  }

  private handleFrame(line: string): void {
    let frame: JsonObject;
    try {
      frame = JSON.parse(line) as JsonObject;
    } catch {
      this.fail(new Error("Raven RPC returned invalid JSON"));
      this.socket.destroy();
      return;
    }
    if (frame.id === undefined && typeof frame.method === "string") {
      if (frame.method === "event") {
        const params = frame.params as { subscription_id?: string; event?: TurnEvent } | undefined;
        if (params?.subscription_id && params.event) {
          for (const listener of this.subscriptions.get(params.subscription_id) ?? []) {
            listener(params.event);
          }
        }
        return;
      }
      const notification = { method: frame.method, params: (frame.params as JsonObject) ?? {} };
      for (const listener of this.notificationListeners) {
        listener(notification);
      }
      return;
    }

    const id = typeof frame.id === "number" ? frame.id : Number(frame.id);
    const pending = this.pending.get(id);
    if (!pending) {
      return;
    }
    this.pending.delete(id);
    if (frame.error && typeof frame.error === "object") {
      const error = frame.error as { code?: number; message?: string; data?: unknown };
      pending.reject(new Error(error.message ?? `Raven RPC error ${error.code ?? "unknown"}`));
    } else {
      pending.resolve(frame.result);
    }
  }

  private fail(error: Error): void {
    if (this.closed) {
      return;
    }
    this.closed = true;
    for (const pending of this.pending.values()) {
      pending.reject(error);
    }
    this.pending.clear();
    this.subscriptions.clear();
  }
}

declare global {
  var __ravenWebRpc: RavenRpcClient | undefined;
  var __ravenWebHandshake: Promise<unknown> | undefined;
}

export function getRavenRpcClient(): RavenRpcClient {
  if (!globalThis.__ravenWebRpc) {
    const target = process.env.RAVEN_RPC_SOCKET;
    if (!target) {
      throw new Error("Raven Web must be launched with `raven web`");
    }
    globalThis.__ravenWebRpc = new RavenRpcClient(target, process.env.RAVEN_RPC_TOKEN);
  }
  return globalThis.__ravenWebRpc;
}

export function ensureRavenHandshake(): Promise<unknown> {
  if (!globalThis.__ravenWebHandshake) {
    const client = getRavenRpcClient();
    globalThis.__ravenWebHandshake = client.rpc("system.hello", {
      client_version: "0.1.0",
      client_capabilities: ["web", "sse", "confirm", "clarify"]
    });
  }
  return globalThis.__ravenWebHandshake;
}

export async function ravenRpc<Result>(method: string, params: JsonObject = {}): Promise<Result> {
  await ensureRavenHandshake();
  return getRavenRpcClient().rpc<Result>(method, params);
}
