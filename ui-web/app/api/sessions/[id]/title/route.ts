import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

type Context = { params: Promise<{ id: string }> };

export async function PATCH(request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const payload = (await request.json()) as { title?: string };
    const title = payload.title?.trim();
    if (!title) {
      return NextResponse.json({ error: "Title is required" }, { status: 400 });
    }
    const result = await ravenRpc("session.title", { session_id: id, title });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
