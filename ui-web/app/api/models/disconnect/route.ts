import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { slug?: string };
    if (!body.slug) {
      return errorResponse(new Error("slug is required"), 400);
    }
    return NextResponse.json(await ravenRpc("model.disconnect", { slug: body.slug }));
  } catch (error) {
    return errorResponse(error);
  }
}
