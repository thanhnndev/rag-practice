import { NextRequest, NextResponse } from "next/server";

import { BACKEND_URL, jsonError, readBackendError } from "../backend";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json().catch(() => null);
    const email = typeof body?.email === "string" ? body.email.trim() : "";

    if (!email) {
      return jsonError("Email là bắt buộc.", 400);
    }

    const res = await fetch(`${BACKEND_URL}/api/auth/resend-verification`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });

    if (!res.ok) {
      const message = await readBackendError(
        res,
        "Không thể gửi lại email xác thực. Vui lòng thử lại.",
      );
      return NextResponse.json({ success: false, message }, { status: res.status });
    }

    const data = await res.json();
    return NextResponse.json({ success: true, message: data.message });
  } catch (error) {
    console.error("[auth/resend-verification] Error:", error);
    return jsonError("Internal server error", 500);
  }
}
