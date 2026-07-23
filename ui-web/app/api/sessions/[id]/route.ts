import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { SessionResumeResult } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const result = await ravenRpc<SessionResumeResult>("session.resume", {
      channel: "web",
      cols: 120,
      session_id: id
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}

export async function DELETE(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const result = await ravenRpc<{ deleted: string | null }>("session.delete", {
      session_id: id
    });
    return NextResponse.json(result, { status: result.deleted ? 200 : 404 });
  } catch (error) {
    return errorResponse(error);
  }
}
