import { useState, useEffect, useCallback } from "react";
import type { DependencyList } from "react";

/* ------------------------------------------------------------------ */
/*  Generic data-fetching hook                                         */
/* ------------------------------------------------------------------ */

/**
 * Generic data-fetching hook.
 *
 * @param fetcher - Async function that returns data.
 * @param deps    - Dependency list that triggers a re-fetch on change.
 *                  Pass an empty array to fetch once on mount only.
 * @returns { data, loading, error, refetch }
 */
export function useApi<T>(
  fetcher: () => Promise<T>,
  deps: DependencyList = []
): {
  data: T | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
} {
  const [data, setData] = useState<T | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await fetcher();
      setData(result);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  // Re-fetch when deps change
  useEffect(() => {
    fetch();
  }, [fetch]);

  const refetch = useCallback(async () => {
    await fetch();
  }, [fetch]);

  return { data, loading, error, refetch };
}