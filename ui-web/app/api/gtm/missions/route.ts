import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmMission } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    return NextResponse.json(await ravenRpc<{ missions: GtmMission[] }>("gtm.list"));
  } catch (error) {
    return errorResponse(error);
  }
}

export async function POST() {
  try {
    const result = await ravenRpc<{ mission: GtmMission }>("gtm.demo.create");
    return NextResponse.json(result, { status: 201 });
  } catch (error) {
    return errorResponse(error);
  }
}
