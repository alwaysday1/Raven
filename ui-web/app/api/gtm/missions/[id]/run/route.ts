import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmMission } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function POST(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    return NextResponse.json(await ravenRpc<{ mission: GtmMission; started: boolean }>("gtm.run", { mission_id: id }), { status: 202 });
  } catch (error) {
    return errorResponse(error);
  }
}
