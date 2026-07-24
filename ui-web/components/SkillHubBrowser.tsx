"use client";

import { Check, ChevronLeft, ChevronRight, Copy, Download, ExternalLink, LoaderCircle, PackagePlus, RefreshCw, Search, Star } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import type { SkillHubItem, SkillHubSearchResult } from "@/lib/rpc/types";

const CATEGORIES = [
  "AI-ML", "AUTH", "COMMS", "DATA", "DEV", "DEVOPS-INFRA", "DOC-PROC", "FRONTEND-UI",
  "META", "MULTIMEDIA", "OTHER", "PRODUCTIVITY", "SECURITY", "TESTING", "WORKFLOW", "WRITING"
];
const PAGE_SIZE = 12;

function formatCount(value: number | null): string {
  if (value == null) return "0";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}k`;
  return String(value);
}

export function SkillHubBrowser() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>();
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<SkillHubSearchResult>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [expandedId, setExpandedId] = useState<string>();
  const [copiedId, setCopiedId] = useState<string>();
  const [retryToken, setRetryToken] = useState(0);
  const [installingId, setInstallingId] = useState<string>();
  const [installed, setInstalled] = useState<Record<string, string>>({});
  const [installError, setInstallError] = useState<string>();

  useEffect(() => {
    const handle = setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 350);
    return () => clearTimeout(handle);
  }, [query]);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      setLoading(true);
      setError(undefined);
      try {
        const params = new URLSearchParams({ limit: String(PAGE_SIZE), page: String(page) });
        if (search) params.set("q", search);
        if (category) params.set("category", category);
        const response = await fetch(`/api/skillhub?${params}`, { signal: controller.signal });
        const payload = (await response.json()) as SkillHubSearchResult & { error?: string };
        if (!response.ok) throw new Error(payload.error ?? `Skill Hub request failed (${response.status})`);
        setResult(payload);
        setExpandedId(undefined);
      } catch (requestError) {
        if (controller.signal.aborted) return;
        setError(requestError instanceof Error ? requestError.message : String(requestError));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };
    void load();
    return () => controller.abort();
  }, [category, page, retryToken, search]);

  const totalPages = useMemo(() => result ? Math.max(1, Math.ceil(result.total / PAGE_SIZE)) : 1, [result]);

  const copyInstall = async (skill: SkillHubItem) => {
    await navigator.clipboard.writeText(skill.download_url);
    setCopiedId(skill.id);
    setTimeout(() => setCopiedId((current) => current === skill.id ? undefined : current), 1500);
  };

  const installSkill = async (skill: SkillHubItem) => {
    setInstallingId(skill.id);
    setInstallError(undefined);
    try {
      const response = await fetch("/api/skillhub/install", {
        body: JSON.stringify({ id: skill.id }),
        headers: { "Content-Type": "application/json" },
        method: "POST"
      });
      const payload = (await response.json()) as { dir?: string; error?: string };
      if (!response.ok) throw new Error(payload.error ?? `Install failed (${response.status})`);
      setInstalled((current) => ({ ...current, [skill.id]: payload.dir ?? "" }));
    } catch (requestError) {
      setInstallError(requestError instanceof Error ? requestError.message : String(requestError));
    } finally {
      setInstallingId(undefined);
    }
  };

  return (
    <div className="skillhub">
      <div className="skillhub-toolbar">
        <label className="skillhub-search">
          <Search size={14} />
          <input aria-label="Search Skill Hub" onChange={(event) => setQuery(event.target.value)} placeholder="Search skills on evermind Skill Hub..." value={query} />
        </label>
        {result && <small>{result.total.toLocaleString()} skills</small>}
      </div>
      <div className="skillhub-categories">
        <button className={category ? "" : "active"} onClick={() => { setCategory(undefined); setPage(1); }} type="button">All</button>
        {CATEGORIES.map((item) => (
          <button className={category === item ? "active" : ""} key={item} onClick={() => { setCategory(item); setPage(1); }} type="button">{item}</button>
        ))}
      </div>
      {error ? <div className="skillhub-state">
        <span>{error}</span>
        <button onClick={() => setRetryToken((value) => value + 1)} type="button"><RefreshCw size={13} /> Retry</button>
      </div> : loading ? <div className="skillhub-state"><LoaderCircle className="spin" size={18} /><span>Loading skills…</span></div>
        : !result?.items.length ? <div className="skillhub-state"><span>No skills match this filter.</span></div>
          : <div className="skillhub-grid">
            {result.items.map((skill) => {
              const expanded = expandedId === skill.id;
              return (
                <article className={`skill-card ${expanded ? "expanded" : ""}`} key={skill.id}>
                  <button className="skill-card-main" onClick={() => setExpandedId(expanded ? undefined : skill.id)} type="button">
                    <header>
                      <strong>{skill.name}</strong>
                      <span className="skill-category">{skill.category}</span>
                    </header>
                    <p>{skill.description}</p>
                    <footer>
                      <span title="Repository stars"><Star size={11} /> {formatCount(skill.github_star)}</span>
                      <span title="Installs"><Download size={11} /> {formatCount(skill.install_count)}</span>
                      {skill.quality_score != null && <span className="skill-score" title="Quality score">{Math.round(skill.quality_score * 100)}%</span>}
                      {skill.license && <span>{skill.license}</span>}
                    </footer>
                  </button>
                  {expanded && <div className="skill-card-detail">
                    <div className="skill-tags">{skill.tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
                    <small>{skill.skill_id}</small>
                    {installed[skill.id] !== undefined && <small className="skill-installed-path">Installed to {installed[skill.id]}</small>}
                    {installError && installingId === undefined && expandedId === skill.id && <small className="skill-install-error" role="alert">{installError}</small>}
                    <div className="skill-card-actions">
                      {installed[skill.id] !== undefined
                        ? <button className="installed" disabled type="button"><Check size={13} /> Installed</button>
                        : <button className="primary" disabled={installingId === skill.id} onClick={() => void installSkill(skill)} type="button">
                          {installingId === skill.id ? <><LoaderCircle className="spin" size={13} /> Installing…</> : <><PackagePlus size={13} /> Install</>}
                        </button>}
                      <a href={skill.source_url} rel="noreferrer" target="_blank"><ExternalLink size={13} /> Source</a>
                      <button onClick={() => void copyInstall(skill)} type="button">
                        {copiedId === skill.id ? <><Check size={13} /> Copied</> : <><Copy size={13} /> Copy download URL</>}
                      </button>
                    </div>
                  </div>}
                </article>
              );
            })}
          </div>}
      <div className="skillhub-pager">
        <button disabled={page <= 1 || loading} onClick={() => setPage((value) => value - 1)} type="button"><ChevronLeft size={14} /> Prev</button>
        <span>Page {page} / {totalPages.toLocaleString()}</span>
        <button disabled={loading || (!!result && page >= totalPages)} onClick={() => setPage((value) => value + 1)} type="button">Next <ChevronRight size={14} /></button>
      </div>
    </div>
  );
}
