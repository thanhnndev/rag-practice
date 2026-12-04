import { useApi } from "@/lib/hooks/useApi";
import { getMetrics } from "@/lib/admin-api";
import type { AdminMetricsResponse } from "@/lib/admin-api";

export { getMetrics } from "@/lib/admin-api";

export interface UseMetricsReturn {
  data: AdminMetricsResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useMetrics(): UseMetricsReturn {
  return useApi(() => getMetrics(), []);
}