import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { api_base?: string; api_key?: string; slug?: string };
    if (!body.slug || !body.api_key) {
      return errorResponse(new Error("slug and api_key are required"), 400);
    }
    const result = await ravenRpc("model.save_key", {
      api_key: body.api_key,
      slug: body.slug,
      ...(body.api_base ? { api_base: body.api_base } : {})
    });
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error);
  }
}
