import { useApi } from "@/lib/hooks/useApi";
import { getDataPipelineStatus } from "@/lib/admin-api";
import type { DataPipelineStatusResponse } from "@/lib/admin-api";

export { getDataPipelineStatus } from "@/lib/admin-api";

export interface UseDataPipelineReturn {
  data: DataPipelineStatusResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useDataPipeline(): UseDataPipelineReturn {
  return useApi(() => getDataPipelineStatus(), []);
}