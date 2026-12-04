import { useState, useEffect, useCallback } from "react";
import type { Session } from "@/lib/api/types";

const PROXY_BASE = "/api/proxy/api";

async function proxyFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${PROXY_BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: ${path}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/* ------------------------------------------------------------------ */
/*  Hook helpers                                                        */
/* ------------------------------------------------------------------ */

/** Return loading/error state for any fetcher that returns T or void */
function useAsyncState<T>() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  return { loading, setLoading, error, setError };
}

/* ------------------------------------------------------------------ */
/*  useSessions — list all sessions                                     */
/* ------------------------------------------------------------------ */

export interface UseSessionsReturn {
  sessions: Session[];
  loading: boolean;
  error: unknown;
}

export function useSessions(): UseSessionsReturn {
  const [sessions, setSessions] = useState<Session[]>([]);
  const { loading, setLoading, error, setError } = useAsyncState();

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    proxyFetch<Session[]>("/sessions/")
      .then((data) => {
        if (!cancelled) setSessions(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [setLoading, setError]);

  return { sessions, loading, error };
}

/* ------------------------------------------------------------------ */
/*  useSession — fetch a single session by id                          */
/* ------------------------------------------------------------------ */

export interface UseSessionReturn {
  session: Session | undefined;
  loading: boolean;
  error: unknown;
}

export function useSession(id: string | null): UseSessionReturn {
  const [session, setSession] = useState<Session | undefined>(undefined);
  const { loading, setLoading, error, setError } = useAsyncState();

  useEffect(() => {
    if (!id) {
      setSession(undefined);
      return;
    }
    let cancelled = false;
    setLoading(true);
    proxyFetch<Session>(`/sessions/${id}`)
      .then((data) => {
        if (!cancelled) setSession(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [id, setLoading, setError]);

  return { session, loading, error };
}

/* ------------------------------------------------------------------ */
/*  useCreateSession — create a new session                            */
/* ------------------------------------------------------------------ */

export interface UseCreateSessionReturn {
  createSession: (payload?: unknown) => Promise<Session>;
  loading: boolean;
  error: unknown;
}

export function useCreateSession(): UseCreateSessionReturn {
  const { loading, setLoading, error, setError } = useAsyncState();

  const createSession = useCallback(
    async (payload?: unknown) => {
      setLoading(true);
      setError(null);
      try {
        return await proxyFetch<Session>("/sessions/", {
          method: "POST",
          body: payload ? JSON.stringify(payload) : undefined,
        });
      } catch (err) {
        setError(err);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [setLoading, setError]
  );

  return { createSession, loading, error };
}

/* ------------------------------------------------------------------ */
/*  useDeleteSession — delete a session by id                          */
/* ------------------------------------------------------------------ */

export interface UseDeleteSessionReturn {
  deleteSession: (id: string) => Promise<void>;
  loading: boolean;
  error: unknown;
}

export function useDeleteSession(): UseDeleteSessionReturn {
  const { loading, setLoading, error, setError } = useAsyncState();

  const deleteSession = useCallback(
    async (id: string) => {
      setLoading(true);
      setError(null);
      try {
        await proxyFetch<void>(`/sessions/${id}`, { method: "DELETE" });
      } catch (err) {
        setError(err);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [setLoading, setError]
  );

  return { deleteSession, loading, error };
}
