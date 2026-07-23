import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { readWorkspacePath } from "@/lib/workspace";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  try {
    const url = new URL(request.url);
    const result = await readWorkspacePath(url.searchParams.get("path") ?? "");
    return NextResponse.json(result);
  } catch (error) {
    return errorResponse(error, 400);
  }
}
