import { useApi } from "@/lib/hooks/useApi";
import { getEnhancedMetrics } from "@/lib/admin-api";
import type { EnhancedMetricsResponse } from "@/lib/admin-api";

export { getEnhancedMetrics } from "@/lib/admin-api";

export interface UseEnhancedMetricsReturn {
  data: EnhancedMetricsResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useEnhancedMetrics(window?: string): UseEnhancedMetricsReturn {
  return useApi(() => getEnhancedMetrics(window), []);
}