import { useApi } from "@/lib/hooks/useApi";
import { getTracing } from "@/lib/admin-api";
import type { TracingListResponse } from "@/lib/admin-api";

export { getTracing } from "@/lib/admin-api";

export interface UseTracingReturn {
  data: TracingListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useTracing(offset = 0): UseTracingReturn {
  return useApi(
    () => getTracing(50, offset),
    [offset]
  );
}