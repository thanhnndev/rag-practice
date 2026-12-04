import { useApi } from "@/lib/hooks/useApi";
import { getAuditLogs } from "@/lib/admin-api";
import type { AuditLogListResponse, AuditLogFilters } from "@/lib/admin-api";

export { getAuditLogs } from "@/lib/admin-api";

export interface UseAuditLogsReturn {
  data: AuditLogListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useAuditLogs(
  skip = 0,
  filters?: AuditLogFilters
): UseAuditLogsReturn {
  return useApi(
    () => getAuditLogs(skip, 50, filters),
    // Critical: include [skip, filters] so re-fetching triggers when filters change
    [skip, filters]
  );
}