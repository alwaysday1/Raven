import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmSkillInvocation } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    return NextResponse.json(
      await ravenRpc<{ invocations: GtmSkillInvocation[] }>("gtm.invocations.list", { mission_id: id }),
    );
  } catch (error) {
    return errorResponse(error);
  }
}
