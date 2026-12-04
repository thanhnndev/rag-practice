import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:27480";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { email, password } = body;

    const formData = new URLSearchParams();
    formData.set("username", email);
    formData.set("password", password);

    const res = await fetch(`${BACKEND_URL}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: formData.toString(),
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: "Login failed" }));
      return NextResponse.json(
        { error: error.detail || "Invalid credentials" },
        { status: res.status }
      );
    }

    const data = await res.json();
    
    // Get user info from backend to return proper response
    let role = "user";
    let userEmail = email;
    
    try {
      const meRes = await fetch(`${BACKEND_URL}/api/auth/me`, {
        headers: { Authorization: `Bearer ${data.access_token}` },
      });
      if (meRes.ok) {
        const meData = await meRes.json();
        role = meData.role || "user";
        userEmail = meData.email || email;
      }
    } catch {
      // Fallback: try to get role from token
      role = data.role || "user";
    }

    const response = NextResponse.json({
      email: userEmail,
      role: role,
    });

    // Use the backend's token directly (don't create a new one)
    // This ensures the token is consistent with what the backend validates
    response.cookies.set("session", data.access_token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: 60 * 60 * 24, // 24h
    });

    return response;
  } catch (error) {
    console.error("[auth/login] Error:", error);
    return NextResponse.json({ error: "Internal server error" }, { status: 500 });
  }
}
