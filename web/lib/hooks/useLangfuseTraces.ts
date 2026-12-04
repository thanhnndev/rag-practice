import { useApi } from "@/lib/hooks/useApi";
import { getLangfuseTraces } from "@/lib/admin-api";
import type { LangfuseTraceListResponse } from "@/lib/admin-api";

export { getLangfuseTraces, getLangfuseTraceDetail } from "@/lib/admin-api";

export interface UseLangfuseTracesReturn {
  data: LangfuseTraceListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useLangfuseTraces(offset = 0): UseLangfuseTracesReturn {
  return useApi(
    () => getLangfuseTraces(50, offset),
    [offset]
  );
}
