import { getRavenRpcClient, ensureRavenHandshake } from "@/lib/rpc/client";
import type { RpcNotification, TurnEvent } from "@/lib/rpc/types";
import { isWebSessionId } from "@/lib/http";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: Request, context: Context) {
  const { id } = await context.params;
  if (!isWebSessionId(id)) {
    return Response.json({ error: "Invalid Web session" }, { status: 400 });
  }
  await ensureRavenHandshake();
  const rpc = getRavenRpcClient();
  const encoder = new TextEncoder();
  let unsubscribeTurn: (() => Promise<void>) | undefined;
  let unsubscribeNotifications: (() => void) | undefined;
  let heartbeat: ReturnType<typeof setInterval> | undefined;
  let cleanedUp = false;

  const cleanup = async () => {
    if (cleanedUp) {
      return;
    }
    cleanedUp = true;
    if (heartbeat) {
      clearInterval(heartbeat);
    }
    unsubscribeNotifications?.();
    await unsubscribeTurn?.();
  };

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (event: TurnEvent | { type: "notification"; payload: RpcNotification }) => {
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
      };
      // Flush a first byte before the subscribe round-trip: the response
      // headers are held back until the first chunk, and EventSource fires
      // `open` (which gates message sending) only once they arrive.
      controller.enqueue(encoder.encode(": connected\n\n"));
      try {
        unsubscribeTurn = await rpc.subscribe(id, send);
      } catch (error) {
        send({ type: "error", payload: { code: -1, message: error instanceof Error ? error.message : String(error) } });
        controller.close();
        return;
      }
      unsubscribeNotifications = rpc.onNotification((notification) => {
        const conversationId = notification.params.conversation_id;
        if (!conversationId || conversationId === id) {
          send({ type: "notification", payload: notification });
        }
      });
      heartbeat = setInterval(() => controller.enqueue(encoder.encode(": keep-alive\n\n")), 15_000);
    },
    async cancel() {
      await cleanup();
    }
  });

  request.signal.addEventListener("abort", () => {
    void cleanup();
  });

  return new Response(stream, {
    headers: {
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "Content-Type": "text/event-stream"
    }
  });
}
