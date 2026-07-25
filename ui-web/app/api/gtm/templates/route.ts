import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmMissionTemplate } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    return NextResponse.json(await ravenRpc<{ templates: GtmMissionTemplate[] }>("gtm.templates"));
  } catch (error) {
    return errorResponse(error);
  }
}
