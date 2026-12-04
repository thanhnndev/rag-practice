import { useApi } from "@/lib/hooks/useApi";
import { getFeedbackStats } from "@/lib/admin-api";

export interface UseFeedbackStatsReturn {
  data: import("@/lib/admin-api").FeedbackStatsResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useFeedbackStats(): UseFeedbackStatsReturn {
  return useApi(() => getFeedbackStats(), []);
}