import { useApi } from "@/lib/hooks/useApi";
import { getLangfuseMetrics } from "@/lib/admin-api";
import type { LangfuseMetricsResponse } from "@/lib/admin-api";

export { getLangfuseMetrics } from "@/lib/admin-api";

export interface UseLangfuseMetricsReturn {
  data: LangfuseMetricsResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useLangfuseMetrics(
  window = "7d"
): UseLangfuseMetricsReturn {
  return useApi(() => getLangfuseMetrics(window), [window]);
}
