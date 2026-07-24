import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { ModelOptionsResult } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    return NextResponse.json(await ravenRpc<ModelOptionsResult>("model.options"));
  } catch (error) {
    return errorResponse(error);
  }
}
