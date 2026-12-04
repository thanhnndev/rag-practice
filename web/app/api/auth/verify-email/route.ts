import { NextRequest, NextResponse } from "next/server";

import { BACKEND_URL, jsonError, readBackendError } from "../backend";

export async function GET(request: NextRequest) {
  try {
    const token = request.nextUrl.searchParams.get("token")?.trim();

    if (!token) {
      return jsonError("Missing verification token", 400);
    }

    const url = new URL(`${BACKEND_URL}/api/auth/verify-email`);
    url.searchParams.set("token", token);

    const res = await fetch(url, { method: "GET" });

    if (!res.ok) {
      const message = await readBackendError(
        res,
        "Không thể xác thực email. Vui lòng thử lại.",
      );
      return jsonError(message, res.status);
    }

    const data = await res.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error("[auth/verify-email] Error:", error);
    return jsonError("Internal server error", 500);
  }
}
