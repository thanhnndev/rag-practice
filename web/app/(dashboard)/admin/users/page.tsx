"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import Toast, { ToastType } from "@/components/Toast";
import { createUser, updateUser, getMe, type AdminUser } from "@/lib/admin-api";
import { useUsers } from "@/lib/hooks/useUsers";
import {
  EmptyState,
  ErrorState,
  CopyButton,
  RoleBadge,
  SkeletonRows,
  StatusBadge,
} from "@/components/shared";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import {
  Plus,
  Pencil,
  Ban,
  CheckCircle2,
  XCircle,
  Mail,
  Shield,
  Clock,
  User,
  MessageSquare,
  AlertCircle,
  Search,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { AdminSessionSheet } from "@/components/admin/AdminSessionSheet";
import { listUserSessions, type AdminSessionListItem } from "@/lib/admin-api";

function userEmailInitials(email: string): string {
  const local = email.split("@")[0] ?? email;
  const parts = local.replace(/[^a-zA-Z0-9]/g, " ").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0]![0]! + parts[1]![0]!).toUpperCase();
  }
  const s = local.slice(0, 2).toUpperCase();
  return s.length ? s : "?";
}

/** Hiển thị dòng tên từ email (phần local, viết hoa từng từ). */
function displayNameFromEmail(email: string): string {
  const local = email.split("@")[0] ?? email;
  return local
    .replace(/[._-]+/g, " ")
    .trim()
    .split(/\s+/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}

function TableRolePill({ role }: { role: string }) {
  const isAdmin = role === "admin";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        isAdmin
          ? "border-tertiary-container/20 bg-tertiary-container/10 text-tertiary-container"
          : "border-outline-variant bg-surface-container-highest text-on-surface-variant"
      }`}
    >
      {isAdmin ? "Quản trị viên" : "Người dùng"}
    </span>
  );
}

function TableStatusPill({ active }: { active: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        active
          ? "border-secondary-container/50 bg-secondary-container/20 text-on-secondary-container"
          : "border-error-container bg-error-container/50 text-on-error-container"
      }`}
    >
      <span
        className={`size-1.5 rounded-full ${active ? "bg-secondary" : "bg-error"}`}
      />
      {active ? "Hoạt động" : "Tạm khóa"}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Create User Modal
// ---------------------------------------------------------------------------

interface CreateModalProps {
  onClose: () => void;
  onSubmit: (email: string, password: string, role: string, isActive: boolean) => Promise<void>;
}

function CreateUserModal({ onClose, onSubmit }: CreateModalProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("user");
  const [isActive, setIsActive] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!email || !password) {
      setError("Email và mật khẩu là bắt buộc.");
      return;
    }
    if (password.length < 8) {
      setError("Mật khẩu phải có ít nhất 8 ký tự.");
      return;
    }
    setSubmitting(true);
    try {
      await onSubmit(email, password, role, isActive);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo người dùng.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content p-6">
        <h2 className="mb-4 text-lg font-semibold text-[var(--color-on-surface)]">
          Tạo người dùng
        </h2>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--color-on-surface-variant)]">
              Email
            </label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="admin-input w-full px-3 py-2 text-sm"
              placeholder="user@example.com"
              autoFocus
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--color-on-surface-variant)]">
              Mật khẩu
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="admin-input w-full px-3 py-2 text-sm"
              placeholder="Tối thiểu 8 ký tự"
            />
          </div>
          <div className="flex gap-4">
            <div className="flex-1">
              <label className="mb-1 block text-sm font-medium text-[var(--color-on-surface-variant)]">
                Role
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="admin-input w-full px-3 py-2 text-sm"
              >
                <option value="user">User</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-sm text-[var(--color-on-surface-variant)]">
                <input
                  type="checkbox"
                  checked={isActive}
                  onChange={(e) => setIsActive(e.target.checked)}
                  className="h-4 w-4 rounded border-[var(--color-outline-variant)]"
                />
                Active
              </label>
            </div>
          </div>
          {error && (
            <p className="text-sm text-[var(--color-error)]">{error}</p>
          )}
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
              {submitting ? "Đang tạo..." : "Tạo"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Edit User Modal
// ---------------------------------------------------------------------------

interface EditModalProps {
  user: AdminUser;
  currentUserId: string;
  onClose: () => void;
  onSubmit: (userId: string, role: string, isActive: boolean) => Promise<void>;
}

function EditUserModal({ user, currentUserId, onClose, onSubmit }: EditModalProps) {
  const [role, setRole] = useState(user.role);
  const [isActive, setIsActive] = useState(user.is_active);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await onSubmit(user.id, role, isActive);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật người dùng.");
    } finally {
      setSubmitting(false);
    }
  };

  const isSelf = user.id === currentUserId;

  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content p-6">
        <h2 className="mb-1 text-lg font-semibold text-[var(--color-on-surface)]">
          Chỉnh sửa người dùng
        </h2>
        <p className="mb-4 text-sm text-[var(--color-on-surface-variant)]">{user.email}</p>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--color-on-surface-variant)]">
              Role
            </label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="admin-input w-full px-3 py-2 text-sm"
            >
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <div>
            <label className="flex items-center gap-2 text-sm text-[var(--color-on-surface-variant)]">
              <input
                type="checkbox"
                checked={isActive}
                onChange={(e) => setIsActive(e.target.checked)}
                className="h-4 w-4 rounded border-[var(--color-outline-variant)]"
                disabled={isSelf}
              />
              Hoạt động
              {isSelf && (
                <span className="ml-1 text-xs text-[var(--color-error)]">
                  (không thể tự vô hiệu hóa)
                </span>
              )}
            </label>
          </div>
          {error && (
            <p className="text-sm text-[var(--color-error)]">{error}</p>
          )}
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
              {submitting ? "Đang lưu..." : "Lưu"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Confirm toggle dialog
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
        <h3 className="mb-2 text-base font-semibold text-[var(--color-on-surface)]">
          {title}
        </h3>
        <p className="mb-4 text-sm text-[var(--color-on-surface-variant)]">{message}</p>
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
// User Detail Sheet
// ---------------------------------------------------------------------------

function UserDetailSheet({
  user,
  open,
  onOpenChange,
}: {
  user: AdminUser | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [sessions, setSessions] = useState<AdminSessionListItem[]>([]);
  const [sessionTotal, setSessionTotal] = useState(0);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);
  const [sessionForDetail, setSessionForDetail] = useState<AdminSessionListItem | null>(null);

  useEffect(() => {
    if (!open) {
      setSessionForDetail(null);
    }
    if (!open || !user) {
      setSessions([]);
      setSessionTotal(0);
      setSessionsLoading(false);
      setSessionsError(null);
      return;
    }

    let cancelled = false;
    setSessionsLoading(true);
    setSessionsError(null);

    listUserSessions(user.id, 0, 10)
      .then((data) => {
        if (!cancelled) {
          setSessions(data.items ?? []);
          setSessionTotal(data.total ?? 0);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setSessionsError(err instanceof Error ? err.message : "Failed to load sessions");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setSessionsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [open, user?.id]);

  if (!user) return null;

  const sessionsListUrl = `/admin/sessions?user_id=${encodeURIComponent(user.id)}&user_email=${encodeURIComponent(user.email)}`;

  return (
    <>
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right">
        <SheetHeader>
          <SheetTitle>Chi tiết người dùng</SheetTitle>
          <SheetDescription>
            {user.email}
          </SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-4 p-4">
          {/* User ID */}
          <div className="flex items-center gap-3">
            <User className="h-4 w-4 text-[var(--color-on-surface-variant)]" />
            <div className="min-w-0 flex-1">
              <p className="text-xs text-[var(--color-on-surface-variant)]">ID người dùng</p>
              <div className="flex items-center gap-1">
                <p className="truncate text-sm font-mono text-[var(--color-on-surface)]">{user.id}</p>
                <CopyButton text={user.id} />
              </div>
            </div>
          </div>

          {/* Email */}
          <div className="flex items-center gap-3">
            <Mail className="h-4 w-4 text-[var(--color-on-surface-variant)]" />
            <div>
              <p className="text-xs text-[var(--color-on-surface-variant)]">Email</p>
              <p className="text-sm font-medium text-[var(--color-on-surface)]">{user.email}</p>
            </div>
          </div>

          {/* Role */}
          <div className="flex items-center gap-3">
            <Shield className="h-4 w-4 text-[var(--color-on-surface-variant)]" />
            <div>
              <p className="text-xs text-[var(--color-on-surface-variant)]">Vai trò</p>
              <RoleBadge role={user.role} />
            </div>
          </div>

          {/* Status */}
          <div className="flex items-center gap-3">
            {user.is_active ? (
              <CheckCircle2 className="h-4 w-4 text-[var(--color-secondary)]" />
            ) : (
              <XCircle className="h-4 w-4 text-[var(--color-error)]" />
            )}
            <div>
              <p className="text-xs text-[var(--color-on-surface-variant)]">Trạng thái</p>
              <StatusBadge active={user.is_active} />
            </div>
          </div>

          {/* Created */}
          <div className="flex items-center gap-3">
            <Clock className="h-4 w-4 text-[var(--color-on-surface-variant)]" />
            <div>
              <p className="text-xs text-[var(--color-on-surface-variant)]">Ngày tạo</p>
              <p className="text-sm text-[var(--color-on-surface)]">
                {new Date(user.created_at).toLocaleDateString(undefined, {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
              </p>
            </div>
          </div>

          {/* Activity Section */}
          <div className="glass-panel mt-2 rounded-lg p-4">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <MessageSquare className="h-4 w-4 text-[var(--color-on-surface-variant)]" />
              <h3 className="text-sm font-semibold text-[var(--color-on-surface)]">
                Hoạt động
              </h3>
              <span className="ml-auto text-xs text-[var(--color-on-surface-variant)]">
                {sessionTotal} phiên
              </span>
              <Link
                href={sessionsListUrl}
                className="text-xs font-medium text-[var(--color-primary)] underline-offset-2 hover:underline"
              >
                Tất cả phiên
              </Link>
            </div>

            {sessionsLoading && (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <div key={i} className="animate-pulse space-y-1">
                    <div className="h-4 w-3/4 rounded bg-[var(--color-surface-container-high)]" />
                    <div className="h-3 w-1/2 rounded bg-[var(--color-surface-container-high)]" />
                  </div>
                ))}
              </div>
            )}

            {sessionsError && (
              <div className="flex items-center gap-2 rounded-lg bg-[var(--color-error-container)]/20 p-3 text-sm text-[var(--color-error)]">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>Không thể tải phiên</span>
              </div>
            )}

            {!sessionsLoading && !sessionsError && sessions.length === 0 && (
              <p className="py-2 text-center text-xs text-[var(--color-on-surface-variant)]">
                Không tìm thấy phiên nào.
              </p>
            )}

            {!sessionsLoading && !sessionsError && sessions.length > 0 && (
              <div className="space-y-2">
                {sessions.map((session) => (
                  <div
                    key={session.id}
                    className="flex flex-col gap-2 rounded-md border border-[var(--color-outline-variant)]/20 p-3 sm:flex-row sm:items-start sm:justify-between"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-[var(--color-on-surface)]">
                        {session.title || "Phiên chưa đặt tên"}
                      </p>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--color-on-surface-variant)]">
                        <span>{session.message_count} tin nhắn</span>
                        <span>·</span>
                        <span>
                          {new Date(session.created_at).toLocaleDateString(undefined, {
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      </div>
                    </div>
                    <div className="flex shrink-0 gap-2">
                      <button
                        type="button"
                        onClick={() => setSessionForDetail(session)}
                        className="admin-btn-secondary px-3 py-1.5 text-xs font-medium"
                      >
                        Chi tiết
                      </button>
                    </div>
                  </div>
                ))}
                {sessionTotal > 10 && (
                  <p className="pt-1 text-center text-xs text-[var(--color-on-surface-variant)]">
                    Hiển thị 10 trong số {sessionTotal}
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      </SheetContent>
    </Sheet>
    <AdminSessionSheet
      session={sessionForDetail}
      onClose={() => setSessionForDetail(null)}
    />
    </>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

export default function UsersAdminPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [limit] = useState(20);
  const [showCreate, setShowCreate] = useState(false);
  const [editUser, setEditUser] = useState<AdminUser | null>(null);
  const [currentUserId, setCurrentUserId] = useState("");
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    title: string;
    message: string;
    onConfirm: () => void;
  } | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  // Search + filters (applied on current page — API không hỗ trợ lọc server)
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"" | "admin" | "user">("");
  const [statusFilter, setStatusFilter] = useState<"" | "active" | "inactive">(
    "",
  );

  // Sheet state for row-click detail
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const { data, loading, error, refetch } = useUsers(skip, limit);

  useEffect(() => {
    if (data) {
      setUsers(data.items);
      setTotal(data.total);
    }
  }, [data]);

  const showToast = useCallback((message: string, type: ToastType = "info") => {
    setToast({ message, type });
  }, []);

  // Fetch current user ID from /api/me
  useEffect(() => {
    getMe()
      .then((data) => setCurrentUserId(data.id || ""))
      .catch(() => {});
  }, []);

  const handleCreateUser = async (
    email: string,
    password: string,
    role: string,
    isActive: boolean
  ) => {
    await createUser({ email, password, role, is_active: isActive });
    showToast("Người dùng đã được tạo thành công.", "success");
    setShowCreate(false);
    await refetch();
  };

  const handleUpdateUser = async (
    userId: string,
    role: string,
    isActive: boolean
  ) => {
    await updateUser(userId, { role, is_active: isActive });
    showToast("Người dùng đã được cập nhật thành công.", "success");
    setEditUser(null);
    await refetch();
  };

  const handleToggleActive = (user: AdminUser) => {
    if (user.id === currentUserId) {
      showToast("Không thể tự vô hiệu hóa tài khoản của bạn.", "warning");
      return;
    }

    const newActive = !user.is_active;
    setConfirmAction({
      title: newActive ? "Kích hoạt người dùng" : "Vô hiệu hóa người dùng",
      message: newActive
        ? `Kích hoạt ${user.email}? Họ sẽ có thể đăng nhập lại.`
        : `Vô hiệu hóa ${user.email}? Họ sẽ không thể đăng nhập nữa.`,
      onConfirm: async () => {
        setConfirmAction(null);
        setActionLoading(user.id);
        try {
          await updateUser(user.id, { is_active: newActive });
          showToast(
            `Người dùng đã ${newActive ? "kích hoạt" : "vô hiệu hóa"}.`,
            "success"
          );
          await refetch();
        } catch (err: unknown) {
          console.error("[admin/users] Failed to toggle user status:", err);
          showToast(
            err instanceof Error ? err.message : "Failed to update user.",
            "error"
          );
        } finally {
          setActionLoading(null);
        }
      },
    });
  };

  const handleRowClick = (user: AdminUser) => {
    setSelectedUser(user);
    setSheetOpen(true);
  };

  const filteredUsers = users.filter((user) => {
    if (
      search &&
      !user.email.toLowerCase().includes(search.trim().toLowerCase())
    ) {
      return false;
    }
    if (roleFilter && user.role !== roleFilter) return false;
    if (statusFilter === "active" && !user.is_active) return false;
    if (statusFilter === "inactive" && user.is_active) return false;
    return true;
  });

  const hasActiveFilters =
    Boolean(search.trim()) || Boolean(roleFilter) || Boolean(statusFilter);

  const pageStart = total === 0 ? 0 : skip + 1;
  const pageEnd = skip + users.length;

  return (
    <>
      <div className="flex h-full min-h-0 flex-col overflow-auto">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 p-4 md:p-6">
          {/* Page header — template */}
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">
                Quản lý người dùng
              </h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                Quản lý quyền truy cập và phân quyền hệ thống ·{" "}
                <span className="font-semibold text-on-surface">{total}</span>{" "}
                tài khoản
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowCreate(true)}
              className="text-body-md flex items-center justify-center gap-2 rounded-xl bg-primary-container px-6 py-3 font-medium text-on-primary shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-[0_0_20px_rgba(26,86,219,0.4)]"
            >
              <Plus className="size-5" aria-hidden />
              Thêm người dùng
            </button>
          </div>

          {/* Filters — glass-card */}
          <div className="glass-card flex flex-col gap-4 rounded-2xl p-4 md:flex-row md:items-center md:justify-between">
            <div className="relative w-full md:w-96">
              <Search
                className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-outline"
                aria-hidden
              />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm kiếm theo tên hoặc email..."
                className="text-body-md w-full rounded-xl border border-outline-variant bg-surface-container-low py-3 pl-12 pr-4 text-on-surface outline-none transition-all placeholder:text-outline-variant focus:border-primary-container focus:ring-2 focus:ring-primary-container/50"
              />
            </div>
            <div className="flex w-full gap-3 md:w-auto">
              <select
                value={roleFilter}
                onChange={(e) =>
                  setRoleFilter(e.target.value as "" | "admin" | "user")
                }
                aria-label="Lọc vai trò"
                className="text-body-md flex-1 cursor-pointer rounded-xl border border-outline-variant bg-surface-container-low px-4 py-3 text-on-surface outline-none focus:ring-2 focus:ring-primary-container/50 md:min-w-[11rem] md:flex-none"
              >
                <option value="">Tất cả vai trò</option>
                <option value="admin">Quản trị viên</option>
                <option value="user">Người dùng</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as "" | "active" | "inactive")
                }
                aria-label="Lọc trạng thái"
                className="text-body-md flex-1 cursor-pointer rounded-xl border border-outline-variant bg-surface-container-low px-4 py-3 text-on-surface outline-none focus:ring-2 focus:ring-primary-container/50 md:min-w-[11rem] md:flex-none"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="active">Hoạt động</option>
                <option value="inactive">Tạm khóa</option>
              </select>
            </div>
          </div>

          {/* Table + pagination — single glass-card */}
          <div className="glass-card flex min-h-[280px] flex-1 flex-col overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-lowest/50">
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Người dùng
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Vai trò
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Trạng thái
                    </th>
                    <th className="hidden px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant md:table-cell">
                      Ngày tham gia
                    </th>
                    <th className="hidden px-6 py-4 text-right font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant md:table-cell">
                      Thao tác
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {loading ? (
                    <SkeletonRows count={5} colSpan={5} />
                  ) : error ? (
                    <ErrorState
                      message={String(error)}
                      onRetry={refetch}
                      colSpan={5}
                    />
                  ) : filteredUsers.length === 0 ? (
                    <EmptyState
                      message={
                        hasActiveFilters
                          ? "Không có người dùng khớp bộ lọc trên trang này."
                          : undefined
                      }
                      colSpan={5}
                    />
                  ) : (
                    filteredUsers.map((user) => (
                      <tr
                        key={user.id}
                        onClick={() => handleRowClick(user)}
                        className={`group cursor-pointer transition-colors hover:bg-surface-container-low/50 ${!user.is_active ? "opacity-60" : ""}`}
                      >
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-3">
                            <div
                              className={`flex size-10 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
                                user.role === "admin"
                                  ? "bg-primary-fixed text-on-primary-fixed"
                                  : "bg-surface-variant text-on-surface-variant"
                              }`}
                            >
                              {userEmailInitials(user.email)}
                            </div>
                            <div className="min-w-0">
                              <div className="text-body-md flex flex-wrap items-center gap-2 font-semibold text-on-surface">
                                <span className="truncate">
                                  {displayNameFromEmail(user.email)}
                                </span>
                                {user.id === currentUserId && (
                                  <span className="shrink-0 rounded-full bg-surface-container-high px-2 py-0.5 text-[10px] font-medium text-on-surface-variant">
                                    Bạn
                                  </span>
                                )}
                              </div>
                              <div className="text-legal-sm truncate text-on-surface-variant">
                                {user.email}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="px-6 py-4">
                          <TableRolePill role={user.role} />
                        </td>
                        <td className="px-6 py-4">
                          <TableStatusPill active={user.is_active} />
                        </td>
                        <td className="hidden px-6 py-4 text-legal-sm text-on-surface-variant md:table-cell">
                          {new Date(user.created_at).toLocaleDateString("vi-VN")}
                        </td>
                        <td className="hidden px-6 py-4 text-right md:table-cell">
                          <div className="flex items-center justify-end gap-2 opacity-100 md:opacity-0 md:transition-opacity md:group-hover:opacity-100">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setEditUser(user);
                              }}
                              className="rounded-lg p-2 text-on-surface-variant transition-colors hover:bg-surface-container-high hover:text-primary-deep"
                              title="Chỉnh sửa"
                            >
                              <Pencil className="size-4" aria-hidden />
                            </button>
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleToggleActive(user);
                              }}
                              disabled={actionLoading === user.id}
                              className={`rounded-lg p-2 text-on-surface-variant transition-colors hover:bg-surface-container-high disabled:opacity-50 ${
                                user.is_active
                                  ? "hover:text-error"
                                  : "hover:text-secondary"
                              }`}
                              title={
                                user.is_active ? "Tạm khóa" : "Kích hoạt"
                              }
                            >
                              {actionLoading === user.id ? (
                                <span className="text-xs">…</span>
                              ) : user.is_active ? (
                                <Ban className="size-4" aria-hidden />
                              ) : (
                                <CheckCircle2 className="size-4" aria-hidden />
                              )}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {!loading && !error && total > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Hiển thị{" "}
                  <span className="font-semibold text-on-surface">
                    {pageStart}
                  </span>
                  –
                  <span className="font-semibold text-on-surface">
                    {pageEnd}
                  </span>{" "}
                  trên{" "}
                  <span className="font-semibold text-on-surface">{total}</span>{" "}
                  người dùng
                  {hasActiveFilters && (
                    <span className="mt-1 block text-on-surface-variant/85 sm:mt-0 sm:ml-1 sm:inline">
                      · {filteredUsers.length} mục sau lọc (trang hiện tại)
                    </span>
                  )}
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
            <p>
              © {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ
              thống
            </p>
            <p className="text-on-surface-variant/80">
              Tra cứu pháp lý giáo dục · GraphRAG
            </p>
          </footer>
        </div>
      </div>

      {/* User Detail Sheet */}
      <UserDetailSheet
        user={selectedUser}
        open={sheetOpen}
        onOpenChange={setSheetOpen}
      />

      {/* Modals */}
      {showCreate && (
        <CreateUserModal
          onClose={() => setShowCreate(false)}
          onSubmit={handleCreateUser}
        />
      )}
      {editUser && (
        <EditUserModal
          user={editUser}
          currentUserId={currentUserId}
          onClose={() => setEditUser(null)}
          onSubmit={handleUpdateUser}
        />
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
    </>
  );
}
