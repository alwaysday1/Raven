import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmMission } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function POST(request: Request, context: Context) {
  try {
    const { id } = await context.params;
    const payload = await request.json().catch(() => ({})) as { steps?: number };
    const result = await ravenRpc<{ mission: GtmMission }>("gtm.demo.advance", {
      mission_id: id,
      steps: payload.steps ?? 1
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
