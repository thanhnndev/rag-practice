import { NextRequest, NextResponse } from "next/server";
import { verifySessionToken } from "@/lib/auth";

const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:27480";

/**
 * SECURITY: Allowed destination hostnames for proxy requests.
 * Only these explicitly trusted backends can receive proxied requests.
 * This prevents SSRF attacks where an attacker could abuse the proxy
 * to make requests to internal services or external systems.
 */
const ALLOWED_BACKEND_HOSTS = new Set([
  "localhost:27480",
  "127.0.0.1:27480",
  "localhost:8080",
  "127.0.0.1:8080",
]);

/**
 * Extract and validate the hostname from a URL.
 * Returns false if the URL is invalid or the host is not in the allowed list.
 */
function validateBackendHost(url: string): boolean {
  try {
    const parsed = new URL(url);
    const host = parsed.host;

    // SECURITY: Strict allowlist check - only explicitly trusted hosts
    if (!ALLOWED_BACKEND_HOSTS.has(host)) {
      console.warn(
        `[proxy] Blocked request to untrusted host: ${host}. ` +
        `Allowed hosts: ${[...ALLOWED_BACKEND_HOSTS].join(", ")}`
      );
      return false;
    }

    // Block internal/private network addresses via DNS rebinding or misconfiguration
    const privatePatterns = [
      /^127\./,                    // Loopback
      /^10\./,                     // Private Class A
      /^172\.(1[6-9]|2[0-9]|3[0-1])\./,  // Private Class B
      /^192\.168\./,               // Private Class C
      /^169\.254\./,              // Link-local
      /^0\./,                     // Current network
      /^224\./,                   // Multicast
      /^240\./,                   // Reserved
    ];

    for (const pattern of privatePatterns) {
      if (pattern.test(parsed.hostname)) {
        console.warn(`[proxy] Blocked request to private/internal address: ${parsed.hostname}`);
        return false;
      }
    }

    return true;
  } catch {
    console.error(`[proxy] Invalid backend URL: ${url}`);
    return false;
  }
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> }
) {
  return handleProxy(request, params);
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> }
) {
  return handleProxy(request, params);
}

export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> }
) {
  return handleProxy(request, params);
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> }
) {
  return handleProxy(request, params);
}

export async function PUT(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> }
) {
  return handleProxy(request, params);
}

async function handleProxy(
  request: NextRequest,
  paramsPromise: Promise<{ path: string[] }>
) {
  const { path: pathParts } = await paramsPromise;
  const targetPath = pathParts.join("/");
  const url = new URL(request.url);
  const search = url.search;

  // Preserve trailing slash from original request to avoid FastAPI 307 redirects
  // that can cause POST body loss on redirect follow.
  const hasTrailingSlash = url.pathname.endsWith("/");
  const trailingSlash = hasTrailingSlash ? "/" : "";
  const backendUrl = `${BACKEND_URL}/${targetPath}${trailingSlash}${search}`;

  // SECURITY: Validate the backend host before making any request
  if (!validateBackendHost(backendUrl)) {
    return NextResponse.json(
      { error: "Proxy request blocked: untrusted destination" },
      { status: 403 }
    );
  }

  // Read session cookie from request
  const token = request.cookies.get("session")?.value;
  if (!token) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const payload = await verifySessionToken(token);
  if (!payload) {
    return NextResponse.json({ error: "Invalid token" }, { status: 401 });
  }

  // SECURITY: Construct headers carefully - only forward necessary headers
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };

  const contentType = request.headers.get("content-type");
  if (contentType) {
    headers["Content-Type"] = contentType;
  }

  // SECURITY: Explicitly do NOT forward these sensitive headers
  // to prevent leaking authentication to untrusted destinations:
  // - Origin/Referer: Could leak internal paths
  // - Cookie (except our own Bearer token above): Already validated via session
  // Note: X-Forwarded-* headers should only be added by infrastructure, not here

  try {
    const body =
      request.method !== "GET" && request.method !== "HEAD"
        ? await request.arrayBuffer()
        : undefined;

    const res = await fetch(backendUrl, {
      method: request.method,
      headers,
      body,
      redirect: "follow",
    } as RequestInit);

    const responseHeaders = new Headers();
    res.headers.forEach((value, key) => {
      if (
        !["content-encoding", "transfer-encoding", "connection"].includes(
          key.toLowerCase()
        )
      ) {
        responseHeaders.set(key, value);
      }
    });

    return new NextResponse(res.body, {
      status: res.status,
      headers: responseHeaders,
    });
  } catch (error) {
    console.error(`[proxy] Error forwarding to ${backendUrl}:`, error);
    return NextResponse.json({ error: "Backend unreachable" }, { status: 502 });
  }
}
