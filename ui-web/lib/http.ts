import { NextResponse } from "next/server";

export function errorResponse(error: unknown, status = 500) {
  const message = error instanceof Error ? error.message : "Unexpected Raven Web error";
  return NextResponse.json({ error: message }, { status });
}

export function isWebSessionId(value: string): boolean {
  return value.startsWith("web:") && value.length > 4;
}
