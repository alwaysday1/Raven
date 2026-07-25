import { NextResponse } from "next/server";

import { errorResponse } from "@/lib/http";
import { ravenRpc } from "@/lib/rpc/client";
import type { GtmEvidenceScreenshot } from "@/lib/rpc/types";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, context: Context) {
  try {
    const { id } = await context.params;
    const result = await ravenRpc<{
      screenshot: GtmEvidenceScreenshot;
      content_type: string;
      data_base64: string;
    }>("gtm.evidence.get", { evidence_id: id });
    return new NextResponse(Buffer.from(result.data_base64, "base64"), {
      headers: {
        "Cache-Control": "no-store",
        "Content-Type": result.content_type,
        "X-Raven-Evidence-Id": result.screenshot.id,
      },
    });
  } catch (error) {
    return errorResponse(error);
  }
}
