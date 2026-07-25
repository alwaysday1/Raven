import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmMission } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    const result = await ravenRpc<{ mission: GtmMission }>("gtm.get", { mission_id: id });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
