"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Ban, Check, Plus, KeyRound, Mail, Calendar, ChevronLeft, ChevronRight } from "lucide-react";
import Toast, { ToastType } from "@/components/Toast";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/shared";
import { AdminFilterBar, EmptyState, ErrorState, SkeletonRows, StatusBadge, CopyButton } from "@/components/shared";
import {
  createKey,
  revokeKey,
  type AdminUser,
  type AdminKeyItem,
  type AdminKeyListResponse,
} from "@/lib/admin-api";
import { useKeys } from "@/lib/hooks/useKeys";
import { useActiveUsers } from "@/lib/hooks/useUsers";

// ---------------------------------------------------------------------------
// Raw key display (shown once after creation)
// ---------------------------------------------------------------------------

function RawKeyDisplay({
  rawKey,
  onDone,
}: {
  rawKey: string;
  onDone: () => void;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(rawKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard not available — user can select manually
    }
  };

  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content max-w-lg p-6">
        <div className="mb-2 flex items-center gap-2">
          <AlertTriangle className="h-6 w-6 text-error" />
          <h2 className="text-lg font-semibold text-on-surface">
            Khóa API đã được tạo
          </h2>
        </div>
        <p className="mb-4 text-sm text-error">
          Sao chép khóa này ngay. Nó sẽ <strong>không bao giờ</strong> được hiển thị lại.
        </p>
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-high p-3 font-mono text-xs break-all">
          <code className="flex-1 text-on-surface">
            {rawKey}
          </code>
          <button
            onClick={handleCopy}
            className="admin-btn-primary shrink-0 px-3 py-1.5 text-xs font-medium"
          >
            {copied ? (<><Check className="h-3.5 w-3.5 mr-1" />Đã sao chép</>) : "Sao chép"}
          </button>
        </div>
        <div className="flex justify-end">
          <button
            onClick={onDone}
            className="admin-btn-primary px-4 py-2 text-sm font-medium"
          >
            Xong
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Create Key Modal
// ---------------------------------------------------------------------------

interface CreateKeyModalProps {
  users: AdminUser[];
  onClose: () => void;
  onSubmit: (userId: string, name?: string) => Promise<void>;
}

function CreateKeyModal({ users, onClose, onSubmit }: CreateKeyModalProps) {
  const [userId, setUserId] = useState("");
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!userId) {
      setError("Vui lòng chọn một người dùng.");
      return;
    }
    setSubmitting(true);
    try {
      await onSubmit(userId, name || undefined);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo khóa.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content p-6">
        <h2 className="mb-4 text-lg font-semibold text-on-surface">
          Create API Key
        </h2>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium text-on-surface-variant">
              User
            </label>
            <select
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
              className="admin-input w-full px-3 py-2 text-sm"
              autoFocus
            >
              <option value="">Chọn một người dùng…</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.email} ({u.role})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-on-surface-variant">
              Tên khóa <span className="text-on-surface-variant opacity-50">(tùy chọn)</span>
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="admin-input w-full px-3 py-2 text-sm"
              placeholder="VD: Khóa API Production"
            />
          </div>
          {error && <p className="text-sm text-error">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="admin-btn-secondary px-4 py-2 text-sm font-medium"
              disabled={submitting}
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="admin-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-50"
            >
              {submitting ? "Đang tạo..." : "Tạo khóa"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Confirm Dialog
// ---------------------------------------------------------------------------

function ConfirmDialog({
  title,
  message,
  onConfirm,
  onCancel,
}: {
  title: string;
  message: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content p-6">
        <h3 className="mb-2 text-base font-semibold text-on-surface">
          {title}
        </h3>
        <p className="mb-4 text-sm text-on-surface-variant">{message}</p>
        <div className="flex justify-end gap-2">
          <button
            onClick={onCancel}
            className="admin-btn-secondary px-4 py-2 text-sm font-medium"
          >
            Hủy
          </button>
          <button
            onClick={onConfirm}
            className="admin-btn-primary px-4 py-2 text-sm font-medium"
          >
            Xác nhận
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

export default function KeysAdminPage() {
  const [keys, setKeys] = useState<AdminKeyItem[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [limit] = useState(20);
  const [showCreate, setShowCreate] = useState(false);
  const [rawKey, setRawKey] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    title: string;
    message: string;
    onConfirm: () => void;
  } | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [selectedKey, setSelectedKey] = useState<AdminKeyItem | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const { data: keysData, loading, error, refetch } = useKeys(skip, limit);
  const { data: activeUsersData } = useActiveUsers();

  const activeUsers = activeUsersData?.items.filter((u) => u.is_active) ?? [];

  useEffect(() => {
    if (keysData) {
      setKeys(keysData.items);
      setTotal(keysData.total);
    }
  }, [keysData]);

  const showToast = useCallback((message: string, type: ToastType = "info") => {
    setToast({ message, type });
  }, []);

  const handleCreateKey = async (userId: string, name?: string) => {
    const result = await createKey({ user_id: userId, name });
    setRawKey(result.raw_key);
    showToast("Khóa API đã được tạo thành công.", "success");
    setShowCreate(false);
    await refetch();
  };

  const handleRevokeKey = (key: AdminKeyItem) => {
    setConfirmAction({
      title: "Thu hồi khóa API",
      message: `Thu hồi "${key.name || key.id.slice(0, 8)}…" của ${key.user_email}? Hành động này không thể hoàn tác.`,
      onConfirm: async () => {
        setConfirmAction(null);
        setActionLoading(key.id);
        try {
          await revokeKey(key.id);
          showToast("Khóa API đã được thu hồi.", "success");
          await refetch();
        } catch (err: unknown) {
          console.error("[admin/keys] Failed to revoke key:", err);
          showToast(
            err instanceof Error ? err.message : "Không thể thu hồi khóa.",
            "error"
          );
        } finally {
          setActionLoading(null);
        }
      },
    });
  };

  const handleClearFilters = () => {
    setSearch("");
  };

  const filteredKeys = keys.filter((key) => {
    if (!search) return true;
    const lower = search.toLowerCase();
    return (
      key.user_email.toLowerCase().includes(lower) ||
      (key.name && key.name.toLowerCase().includes(lower)) ||
      key.id.toString().toLowerCase().includes(lower)
    );
  });

  const handleRowClick = (key: AdminKeyItem) => {
    setSelectedKey(key);
    setSheetOpen(true);
  };

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">Khóa API</h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                <span className="font-semibold text-on-surface">{total}</span> khóa
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowCreate(true)}
              className="text-body-md flex items-center justify-center gap-2 rounded-xl bg-primary-container px-6 py-3 font-medium text-on-primary shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-[0_0_20px_rgba(26,86,219,0.4)]"
            >
              <Plus className="size-5" aria-hidden />
              Khóa mới
            </button>
          </div>

          <AdminFilterBar
            search={search}
            onSearchChange={setSearch}
            searchPlaceholder="Tìm kiếm theo email người dùng hoặc tên khóa..."
            onClear={handleClearFilters}
          />

          <div className="glass-card flex min-h-[280px] flex-col overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-lowest/50">
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      ID khóa
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Email người dùng
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Tên
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Trạng thái
                    </th>
                    <th className="hidden px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant md:table-cell">
                      Ngày tạo
                    </th>
                    <th className="hidden px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant md:table-cell">
                      Thao tác
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {loading ? (
                    <SkeletonRows count={5} colSpan={6} />
                  ) : error ? (
                    <ErrorState message={String(error)} onRetry={refetch} colSpan={6} />
                  ) : filteredKeys.length === 0 ? (
                    <EmptyState colSpan={6} />
                  ) : (
                    filteredKeys.map((key) => (
                      <tr
                        key={key.id}
                        className="cursor-pointer transition-colors hover:bg-surface-container-low/50"
                        onClick={() => handleRowClick(key)}
                      >
                        <td className="px-6 py-4 font-mono text-xs text-on-surface-variant">
                          {key.id.toString().slice(0, 8)}…
                        </td>
                        <td className="px-6 py-4 font-medium text-on-surface">{key.user_email}</td>
                        <td className="px-6 py-4 text-on-surface-variant">
                          {key.name || (
                            <span className="italic text-on-surface-variant opacity-50">Chưa đặt tên</span>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          <StatusBadge active={key.is_active} />
                        </td>
                        <td className="hidden px-6 py-4 text-on-surface-variant md:table-cell">
                          {new Date(key.created_at).toLocaleDateString(undefined, {
                            year: "numeric",
                            month: "short",
                            day: "numeric",
                          })}
                        </td>
                        <td className="hidden px-6 py-4 md:table-cell">
                          {key.is_active ? (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleRevokeKey(key);
                              }}
                              disabled={actionLoading === key.id}
                              className="rounded-lg p-2 text-error transition-colors hover:bg-error-container/30 disabled:opacity-50"
                              title="Thu hồi khóa"
                            >
                              {actionLoading === key.id ? (
                                <span className="text-xs">...</span>
                              ) : (
                                <Ban className="size-4" />
                              )}
                            </button>
                          ) : (
                            <span className="text-xs text-on-surface-variant opacity-50">Đã thu hồi</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {!loading && !error && filteredKeys.length > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Hiển thị{" "}
                  <span className="font-semibold text-on-surface">{skip + 1}</span>–
                  <span className="font-semibold text-on-surface">
                    {Math.min(skip + filteredKeys.length, total)}
                  </span>{" "}
                  của <span className="font-semibold text-on-surface">{total}</span>
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSkip((s) => Math.max(0, s - limit))}
                    disabled={skip === 0}
                    className="rounded-lg border border-outline-variant p-2 text-on-surface-variant transition-colors hover:bg-surface-container-low disabled:opacity-50"
                    aria-label="Trang trước"
                  >
                    <ChevronLeft className="size-4" aria-hidden />
                  </button>
                  <button
                    type="button"
                    onClick={() => setSkip((s) => s + limit)}
                    disabled={skip + limit >= total}
                    className="rounded-lg border border-outline-variant p-2 text-on-surface-variant transition-colors hover:bg-surface-container-low disabled:opacity-50"
                    aria-label="Trang sau"
                  >
                    <ChevronRight className="size-4" aria-hidden />
                  </button>
                </div>
              </div>
            )}
          </div>

          <footer className="text-legal-sm flex flex-col justify-between gap-2 border-t border-outline-variant/25 pt-4 text-on-surface-variant sm:flex-row sm:items-center">
            <p>© {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ thống</p>
            <p className="text-on-surface-variant/80">Khóa API truy cập</p>
          </footer>
        </div>
      </div>

      {/* Modals */}
      {showCreate && (
        <CreateKeyModal
          users={activeUsers}
          onClose={() => setShowCreate(false)}
          onSubmit={handleCreateKey}
        />
      )}
      {rawKey && (
        <RawKeyDisplay rawKey={rawKey} onDone={() => setRawKey(null)} />
      )}
      {confirmAction && (
        <ConfirmDialog
          title={confirmAction.title}
          message={confirmAction.message}
          onConfirm={confirmAction.onConfirm}
          onCancel={() => setConfirmAction(null)}
        />
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-4 right-4 z-50">
          <Toast
            message={toast.message}
            type={toast.type}
            onClose={() => setToast(null)}
          />
        </div>
      )}

      {/* Detail Sheet */}
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="right">
          <SheetHeader>
            <SheetTitle>Chi tiết khóa API</SheetTitle>
            <SheetDescription>
              {selectedKey?.name || "Khóa chưa đặt tên"}
            </SheetDescription>
          </SheetHeader>
          {selectedKey && (
            <div className="flex flex-col gap-4 p-4">
              {/* Key ID */}
              <div className="flex items-center gap-3">
                <KeyRound className="h-4 w-4 text-on-surface-variant" />
                <div className="min-w-0 flex-1">
                  <p className="text-xs text-on-surface-variant">ID khóa</p>
                  <div className="flex items-center gap-1">
                    <p className="truncate text-sm font-mono text-on-surface">
                      {selectedKey.id}
                    </p>
                    <CopyButton text={String(selectedKey.id)} />
                  </div>
                </div>
              </div>

              {/* Name */}
              <div className="flex items-center gap-3">
                <div className="h-4 w-4" /> {/* spacer to align with icon columns */}
                <div>
                  <p className="text-xs text-on-surface-variant">Tên</p>
                  {selectedKey.name ? (
                    <p className="text-sm font-medium text-on-surface">
                      {selectedKey.name}
                    </p>
                  ) : (
                    <p className="text-sm italic text-on-surface-variant">
                      Chưa đặt tên
                    </p>
                  )}
                </div>
              </div>

              {/* User Email */}
              <div className="flex items-center gap-3">
                <Mail className="h-4 w-4 text-on-surface-variant" />
                <div>
                  <p className="text-xs text-on-surface-variant">Người dùng</p>
                  <p className="text-sm font-medium text-on-surface">
                    {selectedKey.user_email}
                  </p>
                </div>
              </div>

              {/* Status */}
              <div className="flex items-center gap-3">
                {selectedKey.is_active ? (
                  <Check className="h-4 w-4 text-secondary" />
                ) : (
                  <Ban className="h-4 w-4 text-error" />
                )}
                <div>
                  <p className="text-xs text-on-surface-variant">Trạng thái</p>
                  <StatusBadge active={selectedKey.is_active} />
                </div>
              </div>

              {/* Created At */}
              <div className="flex items-center gap-3">
                <Calendar className="h-4 w-4 text-on-surface-variant" />
                <div>
                  <p className="text-xs text-on-surface-variant">Ngày tạo</p>
                  <p className="text-sm text-on-surface">
                    {new Date(selectedKey.created_at).toLocaleDateString(undefined, {
                      year: "numeric",
                      month: "long",
                      day: "numeric",
                    })}
                  </p>
                </div>
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}
