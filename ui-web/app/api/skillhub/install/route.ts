import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { id?: string };
    if (!body.id) {
      return errorResponse(new Error("id is required"), 400);
    }
    const result = await ravenRpc<{ slug: string; version: string; dir: string }>("skill.install", { id: body.id });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
