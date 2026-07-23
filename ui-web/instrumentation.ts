export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs" || !process.env.RAVEN_RPC_SOCKET) {
    return;
  }

  const { ensureRavenHandshake } = await import("@/lib/rpc/client");
  await ensureRavenHandshake();
}
