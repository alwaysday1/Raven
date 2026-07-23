import { NextResponse } from "next/server";

import { ravenRpc } from "@/lib/rpc/client";

export const dynamic = "force-dynamic";

export async function GET() {
  const version = await ravenRpc("system.version");
  return NextResponse.json({ ok: true, version });
}
