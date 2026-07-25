"use client";

import { Camera, ExternalLink, RefreshCw, ShieldCheck } from "lucide-react";
import Image from "next/image";
import { useCallback, useEffect, useState } from "react";

import type { GtmEvidenceScreenshot } from "@/lib/rpc/types";

const SCENARIO_LABELS: Record<GtmEvidenceScreenshot["scenario"], string> = {
  creation: "任务创建",
  delivery: "成果交付",
  entry: "自然语言入口",
  evaluation: "独立评估",
  execution: "执行现场",
  recovery: "失败恢复",
};

async function fetchScreenshots(): Promise<GtmEvidenceScreenshot[]> {
  const response = await fetch("/api/gtm/evidence", { cache: "no-store" });
  if (!response.ok) throw new Error(await response.text());
  const payload = await response.json() as { screenshots: GtmEvidenceScreenshot[] };
  return payload.screenshots;
}

export function GtmArchitectureEvidenceGallery() {
  const [screenshots, setScreenshots] = useState<GtmEvidenceScreenshot[]>([]);
  const [error, setError] = useState<string>();

  const load = useCallback(async () => {
    try {
      setScreenshots(await fetchScreenshots());
      setError(undefined);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : String(requestError));
    }
  }, []);

  useEffect(() => {
    let active = true;
    void fetchScreenshots()
      .then((result) => {
        if (active) setScreenshots(result);
      })
      .catch((requestError: unknown) => {
        if (active) setError(requestError instanceof Error ? requestError.message : String(requestError));
      });
    return () => {
      active = false;
    };
  }, []);

  return <section className="gtm-proof-gallery">
    <header>
      <div>
        <span><Camera size={16} /> WEB CAPTURES / 网页实景</span>
        <h2>每张图都来自正在运行的 Raven Web</h2>
        <p>截图文件保存在本地 Raven 运行目录，不进入 Git。页面通过 TUI-RPC 读取清单和图片，避免把设计稿伪装成产品事实。</p>
      </div>
      <button onClick={() => void load()} type="button"><RefreshCw size={15} /> 刷新截图</button>
    </header>

    {error ? <div className="gtm-proof-gallery-empty">截图证据读取失败：{error}</div> : null}
    {!error && screenshots.length === 0 ? <div className="gtm-proof-gallery-empty">
      <Camera size={24} />
      <strong>尚未登记本地网页截图</strong>
      <p>真实 Mission 数据仍会显示在上方；截图注册后会自动出现在这里。</p>
    </div> : null}

    <div className="gtm-proof-gallery-grid">
      {screenshots.map((screenshot, index) => <article key={screenshot.id}>
        <header>
          <span>0{index + 1}</span>
          <b>{SCENARIO_LABELS[screenshot.scenario]}</b>
          <small><ShieldCheck size={13} /> REAL CAPTURE</small>
        </header>
        <div className="gtm-proof-gallery-image">
          <Image
            alt={screenshot.title}
            height={900}
            loading="eager"
            src={`/api/gtm/evidence/${encodeURIComponent(screenshot.id)}`}
            unoptimized
            width={1600}
          />
        </div>
        <div className="gtm-proof-gallery-copy">
          <h3>{screenshot.title}</h3>
          <p>{screenshot.caption}</p>
          <footer>
            <span>{screenshot.mission_id ?? "Raven Web"}</span>
            <time>{new Date(screenshot.captured_at).toLocaleString("zh-CN")}</time>
            {screenshot.source_url ? <a href={screenshot.source_url}><ExternalLink size={13} /> 打开现场</a> : null}
          </footer>
        </div>
      </article>)}
    </div>
  </section>;
}
