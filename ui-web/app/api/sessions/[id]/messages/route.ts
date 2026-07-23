import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

type Context = { params: Promise<{ id: string }> };

export async function POST(request: Request, context: Context) {
  try {
    const { id } = await context.params;
    if (!isWebSessionId(id)) return NextResponse.json({ error: "Invalid Web session" }, { status: 400 });
    const payload = (await request.json()) as { content?: string };
    const content = payload.content?.trim();
    if (!content) {
      return NextResponse.json({ error: "Message is required" }, { status: 400 });
    }
    const result = await ravenRpc("turn.send", {
      session_key: id,
      content,
      channel: "web",
      chat_id: id.split(":").slice(1).join(":") || "default",
      sender_id: "web-user"
    });
    return NextResponse.json(result, { status: 202 });
  } catch (error) {
    return errorResponse(error);
  }
}
