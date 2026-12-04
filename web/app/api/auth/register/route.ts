import { NextRequest, NextResponse } from "next/server";

import { BACKEND_URL, jsonError, readBackendError } from "../backend";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json().catch(() => null);
    const email = typeof body?.email === "string" ? body.email.trim() : "";
    const password = typeof body?.password === "string" ? body.password : "";
    const fullName = typeof body?.fullName === "string" ? body.fullName.trim() : "";

    if (!email || !password) {
      return jsonError("Email và mật khẩu là bắt buộc.", 400);
    }

    const res = await fetch(`${BACKEND_URL}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, full_name: fullName || undefined }),
    });

    if (!res.ok) {
      const message = await readBackendError(
        res,
        "Đăng ký không thành công. Vui lòng thử lại.",
      );
      return jsonError(message, res.status);
    }

    const data = await res.json();
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    console.error("[auth/register] Error:", error);
    return jsonError("Internal server error", 500);
  }
}
