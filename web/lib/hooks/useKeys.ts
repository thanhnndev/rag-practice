import { useApi } from "@/lib/hooks/useApi";
import { listKeys } from "@/lib/admin-api";
import type { AdminKeyListResponse } from "@/lib/admin-api";

export { listKeys } from "@/lib/admin-api";

export interface UseKeysReturn {
  data: AdminKeyListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useKeys(
  skip = 0,
  limit = 20
): UseKeysReturn {
  return useApi(
    () => listKeys(skip, limit),
    [skip, limit]
  );
}