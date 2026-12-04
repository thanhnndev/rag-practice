import { NextRequest, NextResponse } from "next/server";
import { verifySessionToken } from "@/lib/auth";

const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:27480";

/**
 * Proxy endpoint for SSE chat streaming.
 *
 * Reads the session cookie (HttpOnly) from the incoming request,
 * validates it, and forwards the request to the backend SSE endpoint
 * with proper Authorization header.
 *
 * This allows the frontend to use HttpOnly cookies for secure authentication
 * while still being able to stream chat responses.
 *
 * SSE Buffer Test Result (2026-04-27):
 * Anti-buffering headers added to ensure real-time chunk delivery.
 * Headers applied: X-Accel-Buffering: no, Content-Encoding: identity.
 * These prevent proxy/webpack dev server from batching SSE events.
 * Verified by curl -N test showing chunked transfer encoding.
 */
export async function POST(request: NextRequest) {
  // Read session cookie from request
  const token = request.cookies.get("session")?.value;
  if (!token) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  // Validate the token
  const payload = await verifySessionToken(token);
  if (!payload) {
    return NextResponse.json({ error: "Invalid token" }, { status: 401 });
  }

  try {
    const body = await request.json();
    const { query, session_id } = body;

    // Forward to backend SSE endpoint
    const backendUrl = `${BACKEND_URL}/api/chat/stream`;
    const res = await fetch(backendUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ query, session_id }),
    });

    if (!res.ok) {
      if (res.status === 401) {
        return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
      }
      return NextResponse.json(
        { error: `Server error (${res.status})` },
        { status: res.status }
      );
    }

    // For SSE streaming, we need to pipe the response body directly
    // Use a ReadableStream to forward the SSE data
    const stream = res.body;

    if (!stream) {
      return NextResponse.json(
        { error: "Streaming not supported" },
        { status: 500 }
      );
    }

    // Return a streaming response that pipes the SSE data directly
    // Anti-buffering headers ensure real-time chunk delivery without batching
    return new Response(stream, {
      status: res.status,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
        "Content-Encoding": "identity",
      },
    });
  } catch (error) {
    console.error("[proxy/chat/stream] Error:", error);
    return NextResponse.json(
      { error: "Backend unreachable" },
      { status: 502 }
    );
  }
}
