import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function POST(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const result = await ravenRpc<{ message_count?: number; session_id: string | null; title?: string | null }>("session.branch", {
      session_id: id
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
