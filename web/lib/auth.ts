import { jwtVerify } from "jose";

// Server-only: JWT_SECRET_KEY comes from ../.env (loaded in next.config.ts).
const JWT_SECRET = new TextEncoder().encode(
  process.env.JWT_SECRET_KEY || "dev-secret-change-in-production"
);

export interface SessionPayload {
  sub: string;
  email: string;
  role: string;
}

export async function verifySessionToken(token: string): Promise<SessionPayload | null> {
  try {
    const { payload } = await jwtVerify(token, JWT_SECRET, {
      algorithms: ["HS256"],
    });
    return {
      sub: payload.sub as string,
      email: payload.email as string,
      role: payload.role as string,
    };
  } catch {
    return null;
  }
}
