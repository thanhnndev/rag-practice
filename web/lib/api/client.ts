import type { AxiosInstance, AxiosRequestConfig, AxiosResponse } from "axios";
import axios from "axios";
import type { ApiError } from "./types";

/* ------------------------------------------------------------------ */
/*  Axios instance                                                      */
/* ------------------------------------------------------------------ */

/**
 * Shared axios client configured for Next.js proxy calls.
 *
 * baseURL defaults to the relative `/api/proxy` path so Next.js rewrites
 * handle routing in development/production.  Set NEXT_PUBLIC_API_URL to
 * a full origin (e.g. `http://localhost:27480`) to call the backend
 * directly in environments without the proxy.
 *
 * `withCredentials: true` ensures httpOnly session cookies are sent
 * with every request automatically.
 */
export const apiClient: AxiosInstance = axios.create({
  baseURL:
    process.env.NEXT_PUBLIC_API_URL ??
    // Fall back to relative path so Next.js rewrites handle routing
    "",
  withCredentials: true,
  // Timeout matching the backend's 60-second LLM timeout
  timeout: 90_000,
});

/* ------------------------------------------------------------------ */
/*  Response error interceptor                                          */
/* ------------------------------------------------------------------ */

/**
 * Normalise axios error bodies into the shared ApiError shape.
 */
function normaliseApiError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as Record<string, unknown> | undefined;
    return {
      code: (data?.code as string | undefined) ?? error.code,
      message:
        (data?.message as string | undefined) ??
        error.message ??
        "Unknown error",
      status: error.response?.status,
    };
  }
  if (error instanceof Error) {
    return { message: error.message };
  }
  return { message: "An unexpected error occurred" };
}

/** Store the original request config so we can retry after a 401 redirect */
apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      // Redirect to login; the session cookie is no longer valid
      window.location.href = "/login";
    }
    return Promise.reject(normaliseApiError(error));
  }
);

/* ------------------------------------------------------------------ */
/*  Typed REST helpers                                                  */
/* ------------------------------------------------------------------ */

/**
 * GET request
 */
export async function apiGet<T>(
  url: string,
  config?: AxiosRequestConfig
): Promise<T> {
  const { data } = await apiClient.get<T>(url, config);
  return data;
}

/**
 * POST request
 */
export async function apiPost<T>(
  url: string,
  payload?: unknown,
  config?: AxiosRequestConfig
): Promise<T> {
  const { data } = await apiClient.post<T>(url, payload, config);
  return data;
}

/**
 * PATCH request
 */
export async function apiPatch<T>(
  url: string,
  payload?: unknown,
  config?: AxiosRequestConfig
): Promise<T> {
  const { data } = await apiClient.patch<T>(url, payload, config);
  return data;
}

/**
 * DELETE request
 */
export async function apiDelete<T>(
  url: string,
  config?: AxiosRequestConfig
): Promise<T> {
  const { data } = await apiClient.delete<T>(url, config);
  return data;
}

/**
 * Log out by calling the server-side logout endpoint.
 * Uses apiPost to keep auth context (cookies) — the interceptor handles
 * the 401 redirect on failure.
 */
export async function apiLogout(): Promise<void> {
  await apiPost<void>("/api/auth/logout");
}
