import { NextRequest, NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import type { SkillHubSearchResult } from "@/lib/rpc/types";

const SKILL_HUB_SEARCH_URL = "https://skillhub.evermind.ai/openapi/v1/skills/search";

interface SkillHubEnvelope {
  error: string;
  status: number;
  result: SkillHubSearchResult | null;
}

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const upstream = new URL(SKILL_HUB_SEARCH_URL);
  const query = params.get("q")?.trim();
  const category = params.get("category")?.trim();
  if (query) upstream.searchParams.set("q", query);
  if (category) upstream.searchParams.set("category", category);
  upstream.searchParams.set("page", String(Math.max(1, Number(params.get("page")) || 1)));
  upstream.searchParams.set("limit", String(Math.min(50, Math.max(1, Number(params.get("limit")) || 12))));
  try {
    const response = await fetch(upstream, {
      headers: { accept: "application/json" },
      next: { revalidate: 120 },
      signal: AbortSignal.timeout(15_000)
    });
    if (!response.ok) return errorResponse(new Error(`Skill Hub responded with ${response.status}`), 502);
    const payload = (await response.json()) as SkillHubEnvelope;
    if (payload.status !== 0 || !payload.result) {
      return errorResponse(new Error(payload.error || "Skill Hub returned an error"), 502);
    }
    return NextResponse.json(payload.result);
  } catch (error) {
    return errorResponse(error, 502);
  }
}
