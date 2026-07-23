import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

type Context = { params: Promise<{ id: string }> };

export async function POST(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const result = await ravenRpc("turn.cancel", { session_key: id });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
