import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { CliResult, ModelOptionsResult } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const [models, channels, skills, version] = await Promise.all([
      ravenRpc<ModelOptionsResult>("model.options"),
      ravenRpc<CliResult>("cli.dispatch", { argv: ["channels", "list"], width: 120 }),
      ravenRpc<CliResult>("cli.dispatch", { argv: ["skill", "list"], width: 120 }),
      ravenRpc("system.version")
    ]);
    return NextResponse.json({ models, channels, skills, version });
  } catch (error) {
    return errorResponse(error);
  }
}
