import { NextResponse } from "next/server";

import { errorResponse, isWebSessionId } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { ModelOptionsResult } from "@/lib/rpc/types";

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { model?: string; provider?: string; session_id?: string };
    if (!body.model || !body.provider) {
      return errorResponse(new Error("model and provider are required"), 400);
    }
    const options = await ravenRpc<ModelOptionsResult>("model.options");
    const provider = options.providers.find((option) => option.slug === body.provider);
    if (!provider) {
      return errorResponse(new Error(`Unknown provider: ${body.provider}`), 400);
    }
    if (!provider.authenticated) {
      return errorResponse(new Error(`Connect ${provider.name} before selecting a model.`), 409);
    }
    const sessionId = body.session_id && isWebSessionId(body.session_id) ? body.session_id : undefined;
    const result = await ravenRpc("config.set", {
      key: "model",
      provider: body.provider,
      value: body.model,
      ...(sessionId ? { session_id: sessionId } : {})
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
