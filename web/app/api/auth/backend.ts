import { NextResponse } from "next/server";

export { BACKEND_URL } from "@/lib/backend-url";

export async function readBackendError(
  response: Response,
  fallback: string,
): Promise<string> {
  const data = await response.json().catch(() => null);
  return data?.detail || data?.error || data?.message || fallback;
}

export function jsonError(message: string, status: number) {
  return NextResponse.json({ error: message }, { status });
}
