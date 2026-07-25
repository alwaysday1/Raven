"use client";

import { Cable, Check, ChevronDown, ChevronRight, KeyRound, LoaderCircle, Unplug } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import type { ModelOptionProvider, ModelOptionsResult, SessionInfo } from "@/lib/rpc/types";

interface ModelsPanelProps {
  initialOptions?: ModelOptionsResult;
  onModelChange?: (model: string) => void;
  sessionId?: string;
  sessionInfo?: SessionInfo;
}

async function postJson<T>(url: string, body: object): Promise<T> {
  const response = await fetch(url, {
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
    method: "POST"
  });
  const payload = (await response.json()) as T & { error?: string };
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload;
}

export function ModelsPanel({ initialOptions, onModelChange, sessionId, sessionInfo }: ModelsPanelProps) {
  const [options, setOptions] = useState(initialOptions);
  const [expanded, setExpanded] = useState<string>();
  const [keyInput, setKeyInput] = useState("");
  const [baseInput, setBaseInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const refresh = useCallback(async () => {
    const response = await fetch("/api/models");
    if (response.ok) setOptions((await response.json()) as ModelOptionsResult);
  }, []);

  useEffect(() => {
    if (initialOptions) return;
    let active = true;
    const load = async () => {
      const response = await fetch("/api/models");
      if (active && response.ok) setOptions((await response.json()) as ModelOptionsResult);
    };
    void load();
    return () => {
      active = false;
    };
  }, [initialOptions]);

  const toggleProvider = (slug: string) => {
    setExpanded((current) => current === slug ? undefined : slug);
    setKeyInput("");
    setBaseInput("");
    setError(undefined);
  };

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setBusy(false);
    }
  };

  const selectModel = (provider: ModelOptionProvider, model: string) => run(async () => {
    await postJson("/api/models/select", { model, provider: provider.slug, session_id: sessionId });
    await refresh();
    onModelChange?.(model);
  });

  const saveKey = (provider: ModelOptionProvider) => run(async () => {
    await postJson("/api/models/key", {
      api_base: baseInput.trim() || undefined,
      api_key: keyInput.trim(),
      slug: provider.slug
    });
    setKeyInput("");
    setBaseInput("");
    await refresh();
  });

  const disconnect = (provider: ModelOptionProvider) => run(async () => {
    await postJson("/api/models/disconnect", { slug: provider.slug });
    await refresh();
  });

  const currentModel = sessionInfo?.model ?? options?.model ?? "";
  const currentProvider = options?.providers.find((provider) => provider.is_current);
  const isCurrentModel = (provider: ModelOptionProvider, model: string) =>
    currentModel === model || currentModel === `${provider.slug}/${model}`;

  return (
    <div className="models-panel">
      <div className="system-card"><small>Active model</small><strong>{currentModel || "Not configured"}</strong><span>{currentProvider?.name ?? sessionInfo?.provider ?? "provider not set"}</span></div>
      {error && <p className="models-error" role="alert">{error}</p>}
      {options?.providers.map((provider) => {
        const isExpanded = expanded === provider.slug;
        return (
          <div className={`provider-row ${isExpanded ? "expanded" : ""}`} key={provider.slug}>
            <button className="provider-head" onClick={() => toggleProvider(provider.slug)} type="button">
              {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              <Cable size={13} />
              <strong>{provider.name}</strong>
              {provider.is_current && <span className="provider-current">current</span>}
              <small>{provider.authenticated ? "connected" : "not connected"}</small>
            </button>
            {isExpanded && <div className="provider-detail">
              {!provider.authenticated && (
                provider.auth_type === "oauth"
                  ? <p className="provider-hint">{provider.warning || `Authenticate this provider from a terminal.`}</p>
                  : <div className="key-form">
                    <input aria-label={`${provider.name} API key`} onChange={(event) => setKeyInput(event.target.value)} placeholder="API key" type="password" value={keyInput} />
                    {provider.needs_api_base && <input aria-label={`${provider.name} API base URL`} onChange={(event) => setBaseInput(event.target.value)} placeholder="API base URL" value={baseInput} />}
                    <button disabled={busy || !keyInput.trim() || (provider.needs_api_base && !baseInput.trim())} onClick={() => void saveKey(provider)} type="button">
                      {busy ? <LoaderCircle className="spin" size={12} /> : <KeyRound size={12} />} Connect
                    </button>
                  </div>
              )}
              {!provider.authenticated && provider.models.length > 0 && <p className="provider-hint">Connect this provider to select a model.</p>}
              {provider.models.length > 0 && <div className="model-list">
                {provider.models.map((model) => (
                  <button className={isCurrentModel(provider, model) ? "selected" : ""} disabled={busy || !provider.authenticated} key={model} onClick={() => void selectModel(provider, model)} type="button">
                    {isCurrentModel(provider, model) ? <Check size={12} /> : null} {model}
                  </button>
                ))}
              </div>}
              {provider.authenticated
                ? <div className="provider-actions">
                  <button disabled={busy} onClick={() => void disconnect(provider)} type="button"><Unplug size={12} /> Disconnect</button>
                </div>
                : null}
            </div>}
          </div>
        );
      })}
    </div>
  );
}
