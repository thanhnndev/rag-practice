"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { Session } from "@/lib/api/types";

async function fetchSessionList(): Promise<Session[]> {
  const res = await fetch("/api/proxy/api/sessions/", {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    throw new Error(`sessions: HTTP ${res.status}`);
  }
  return res.json();
}

export type SessionsContextValue = {
  sessions: Session[];
  loading: boolean;
  error: unknown;
  refetch: () => Promise<void>;
  addSession: (s: Session) => void;
  removeSession: (id: string) => void;
};

const SessionsContext = createContext<SessionsContextValue | null>(null);

export function SessionsProvider({ children }: { children: ReactNode }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const refetch = useCallback(async () => {
    try {
      setError(null);
      const data = await fetchSessionList();
      setSessions(data);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchSessionList()
      .then((data) => {
        if (!cancelled) setSessions(data);
      })
      .catch((e) => {
        if (!cancelled) setError(e);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const addSession = useCallback((s: Session) => {
    setSessions((prev) => [s, ...prev.filter((x) => x.id !== s.id)]);
  }, []);

  const removeSession = useCallback((id: string) => {
    setSessions((prev) => prev.filter((x) => x.id !== id));
  }, []);

  const sorted = useMemo(
    () =>
      [...sessions].sort(
        (a, b) =>
          new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
      ),
    [sessions]
  );

  const value = useMemo(
    () => ({
      sessions: sorted,
      loading,
      error,
      refetch,
      addSession,
      removeSession,
    }),
    [sorted, loading, error, refetch, addSession, removeSession]
  );

  return (
    <SessionsContext.Provider value={value}>{children}</SessionsContext.Provider>
  );
}

export function useSessionsContext(): SessionsContextValue {
  const ctx = useContext(SessionsContext);
  if (!ctx) {
    throw new Error("useSessionsContext must be used within SessionsProvider");
  }
  return ctx;
}
