import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { jwtVerify } from "jose";

const JWT_SECRET = new TextEncoder().encode(
  process.env.JWT_SECRET_KEY || "dev-secret-change-in-production"
);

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

  // Verify JWT using jose with HS256 algorithm constraint
  try {
    await jwtVerify(sessionCookie.value, JWT_SECRET, {
      algorithms: ["HS256"],
    });
  } catch {
    return redirectToLogin(request, pathname);
  }

  // Verify session token (reused from lib/auth for payload extraction)
  const { verifySessionToken } = await import("@/lib/auth");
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