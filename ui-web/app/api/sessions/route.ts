import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { SessionCreateResult, SessionListItem } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const result = await ravenRpc<{ sessions?: SessionListItem[] }>("session.list", {
      channel: "web",
      limit: 200
    });
    return NextResponse.json({ sessions: result.sessions ?? [] });
  } catch (error) {
    return errorResponse(error);
  }
}

export async function POST() {
  try {
    const result = await ravenRpc<SessionCreateResult>("session.create", {
      channel: "web",
      cols: 120
    });
    return NextResponse.json(result, { status: 201 });
  } catch (error) {
    return errorResponse(error);
  }
}
