import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { verifySessionToken } from "@/lib/auth";

const PUBLIC_PATHS = [
  "/",
  "/login",
  "/register",
  "/api/auth/login",
  "/api/auth/register",
  "/verify-email",
  "/api/auth/verify-email",
  "/api/auth/resend-verification",
];

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Allow public paths
  if (
    PUBLIC_PATHS.some(
      (p) => pathname === p || pathname.startsWith(p + "/")
    )
  ) {
    return NextResponse.next();
  }

  // Check session cookie — Edge-compatible: request.cookies.get(), not next/headers cookies()
  const sessionCookie = request.cookies.get("session");
  if (!sessionCookie?.value) {
    return redirectToLogin(request, pathname);
  }

  const payload = await verifySessionToken(sessionCookie.value);

  if (!payload) {
    return redirectToLogin(request, pathname);
  }

  // Admin-only routes
  if (pathname.startsWith("/admin") && payload.role !== "admin") {
    return NextResponse.redirect(new URL("/chat", request.url));
  }

  // Redirect authenticated users away from login
  const isLogin = pathname === "/login";
  if (isLogin) {
    if (payload.role === "admin") {
      return NextResponse.redirect(new URL("/admin", request.url));
    }
    return NextResponse.redirect(new URL("/chat", request.url));
  }

  // Add user headers for downstream use
  const response = NextResponse.next();
  response.headers.set("x-user-email", payload.email);
  response.headers.set("x-user-role", payload.role);

  return response;
}

function redirectToLogin(request: NextRequest, pathname: string) {
  const loginUrl = new URL("/login", request.url);
  loginUrl.searchParams.set("from", pathname);
  return NextResponse.redirect(loginUrl);
}

export const config = {
  matcher: [
    "/chat/:path*",
    "/admin/:path*",
    "/((?!api|_next/static|_next/image|favicon.ico).*)",
  ],
};