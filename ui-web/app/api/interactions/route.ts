import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

export async function POST(request: Request) {
  try {
    const payload = (await request.json()) as {
      answer?: boolean | string;
      method?: "clarify.respond" | "confirm.respond";
      request_id?: string;
    };
    if (
      !payload.request_id ||
      (payload.method !== "clarify.respond" && payload.method !== "confirm.respond")
    ) {
      return NextResponse.json({ error: "Invalid interaction response" }, { status: 400 });
    }
    const result = await ravenRpc(payload.method, {
      request_id: payload.request_id,
      answer: payload.answer ?? false
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
