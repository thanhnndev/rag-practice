import { useApi } from "@/lib/hooks/useApi";
import { listUsers } from "@/lib/admin-api";
import type { AdminUserListResponse } from "@/lib/admin-api";

export { listUsers } from "@/lib/admin-api";

export interface UseUsersReturn {
  data: AdminUserListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
}

export function useUsers(
  skip = 0,
  limit = 20
): UseUsersReturn {
  return useApi(
    () => listUsers(skip, limit),
    [skip, limit]
  );
}

export function useActiveUsers(): {
  data: AdminUserListResponse | undefined;
  loading: boolean;
  error: unknown;
  refetch: () => void;
} {
  const { data, loading, error, refetch } = useUsers(0, 200);
  return {
    data,
    loading,
    error,
    refetch,
  };
}