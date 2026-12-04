"use client";

import { useCallback, useEffect, useMemo, useState, Fragment } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Coins, ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import Toast, { type ToastType } from "@/components/Toast";
import {
  listUserSessions,
  listAllAdminSessions,
  getSessionDetail,
  getSessionMessages,
  type AdminSessionListItem,
} from "@/lib/admin-api";
import { SkeletonRows, ErrorState, AdminFilterBar, CopyButton } from "@/components/shared";
import {
  AdminSessionSheet,
  RoleBadge,
  TokenBadge,
  FeedbackIndicator,
} from "@/components/admin/AdminSessionSheet";
import {
  ThreadMessageBody,
  ThreadViewToggle,
  type ThreadContentView,
} from "@/components/admin/AdminThreadContent";

/* -------------------------------------------------------------------------- */
/*  Inline thread (expand row) — inner content only; parent supplies <tr><td>. */
/* -------------------------------------------------------------------------- */

function MessageThread({
  sessionId,
  onClose,
}: {
  sessionId: string;
  onClose: () => void;
}) {
  const [messages, setMessages] = useState<
    Awaited<ReturnType<typeof getSessionMessages>>
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [threadView, setThreadView] = useState<ThreadContentView>("markdown");

  useEffect(() => {
    setLoading(true);
    setError(null);
    setThreadView("markdown");
    getSessionMessages(sessionId)
      .then(setMessages)
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, [sessionId]);

  return (
    <div className="rounded-lg border border-outline-variant">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-outline-variant px-4 py-2">
        <span className="text-xs font-medium text-on-surface-variant">
          Luồng tin nhắn ({messages.length})
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {!loading && !error && messages.length > 0 ? (
            <ThreadViewToggle value={threadView} onChange={setThreadView} />
          ) : null}
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-primary-deep hover:underline"
          >
            Đóng
          </button>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3 p-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="animate-pulse space-y-1">
              <div className="h-3 w-24 rounded bg-surface-container-high" />
              <div className="h-12 w-full rounded bg-surface-container" />
            </div>
          ))}
        </div>
      ) : error ? (
        <div className="p-4 text-sm text-error">Lỗi tải tin nhắn: {error}</div>
      ) : messages.length === 0 ? (
        <div className="p-4 text-sm text-on-surface-variant">
          Không có tin nhắn trong phiên này.
        </div>
      ) : (
        <div className="divide-y divide-outline-variant">
          {messages.map((msg) => (
            <div key={msg.id} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <RoleBadge role={msg.role} />
                <span className="text-xs text-on-surface-variant">
                  {new Date(msg.created_at).toLocaleString()}
                </span>
                {msg.role === "assistant" && <TokenBadge message={msg} />}
                <FeedbackIndicator feedback={msg.feedback} />
              </div>
              {msg.tool_calls !== null ? (
                <div className="mt-1 rounded bg-surface-container px-2 py-1 text-xs text-on-surface-variant">
                  Tool: {JSON.stringify(msg.tool_calls).slice(0, 120)}
                  {JSON.stringify(msg.tool_calls).length > 120 ? "..." : ""}
                </div>
              ) : null}
              <div className="mt-1.5 min-w-0">
                <ThreadMessageBody content={msg.content ?? ""} view={threadView} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  Page                                                                      */
/* -------------------------------------------------------------------------- */

export default function AdminSessionsPage() {
  const searchParams = useSearchParams();

  const userId = searchParams.get("user_id") ?? "";
  const userEmail = searchParams.get("user_email") ?? "";
  const sessionIdParam = searchParams.get("session_id") ?? "";

  const [sessions, setSessions] = useState<AdminSessionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [limit] = useState(20);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [expandedSessionId, setExpandedSessionId] = useState<string | null>(null);
  const [selectedSession, setSelectedSession] = useState<AdminSessionListItem | null>(null);
  const [filterSearch, setFilterSearch] = useState("");

  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const showToast = useCallback((message: string, type: ToastType = "info") => {
    setToast({ message, type });
  }, []);

  const searchForServer = useMemo(
    () => (userId ? undefined : filterSearch.trim() || undefined),
    [userId, filterSearch]
  );

  const colCount = userId ? 5 : 6;

  const loadSessions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = userId
        ? await listUserSessions(userId, skip, limit)
        : await listAllAdminSessions(skip, limit, searchForServer);
      setSessions(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [userId, skip, limit, searchForServer]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    if (!sessionIdParam) return;
    const fromList = sessions.find((s) => s.id === sessionIdParam);
    if (fromList) {
      setSelectedSession(fromList);
      return;
    }
    let cancelled = false;
    getSessionDetail(sessionIdParam)
      .then((d) => {
        if (cancelled) return;
        setSelectedSession({
          id: d.id,
          user_id: d.user_id,
          user_email: d.user_email,
          title: d.title,
          message_count: d.message_count,
          total_tokens: d.total_tokens,
          created_at: d.created_at,
          updated_at: d.updated_at,
        });
      })
      .catch(() => {
        if (!cancelled) {
          showToast("Không tìm thấy phiên hoặc không thể tải chi tiết.", "error");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [sessionIdParam, sessions, showToast]);

  const handleToggleExpand = (sessionId: string) => {
    setExpandedSessionId((prev) => (prev === sessionId ? null : sessionId));
  };

  const filteredSessions =
    userId && filterSearch
      ? sessions.filter(
          (s) => s.title?.toLowerCase().includes(filterSearch.toLowerCase()) ?? false
        )
      : sessions;

  const breadcrumbUser = userEmail
    ? userEmail.length > 30
      ? userEmail.slice(0, 30) + "..."
      : userEmail
    : userId;

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <div className="text-body-md flex flex-wrap items-center gap-2 text-on-surface-variant">
                <Link href="/admin/users" className="transition-colors hover:text-primary-deep">
                  Người dùng
                </Link>
                <span aria-hidden>›</span>
                <span className="font-medium text-on-surface">Phiên chat</span>
                {userId ? (
                  <>
                    <span aria-hidden>›</span>
                    <span className="text-on-surface-variant">{breadcrumbUser}</span>
                  </>
                ) : null}
              </div>
              <h1 className="text-headline-xl mt-2 font-bold text-on-surface">
                {userId ? "Phiên chat theo người dùng" : "Tất cả phiên chat"}
              </h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                <span className="font-semibold text-on-surface">{filteredSessions.length}</span>{" "}
                phiên
                {userId && filterSearch ? " sau lọc" : ""} trên trang này
                {!userId && searchForServer ? " (đã lọc máy chủ)" : ""}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={`${process.env.NEXT_PUBLIC_LANGFUSE_HOST ?? "http://localhost:27491"}/project/proj-luat-giao-duc/traces`}
                target="_blank"
                rel="noopener noreferrer"
                className="admin-btn-secondary inline-flex items-center gap-1.5 text-sm"
              >
                Xem trace Langfuse
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
              <Link
                href="/admin/users"
                className="text-body-md inline-flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-low px-4 py-2.5 font-medium text-primary-deep transition-colors hover:bg-surface-container-high"
              >
                <ArrowLeft className="size-4" aria-hidden />
                Danh sách người dùng
              </Link>
            </div>
          </div>

          <AdminFilterBar
            search={filterSearch}
            onSearchChange={(v) => {
              setFilterSearch(v);
              setSkip(0);
            }}
            searchPlaceholder={
              userId
                ? "Lọc theo tiêu đề phiên (trang hiện tại)…"
                : "Tìm theo tiêu đề, email người dùng hoặc ID phiên…"
            }
          />

          <div className="glass-card flex min-h-[280px] flex-col overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-lowest/50">
                    {!userId ? (
                      <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                        Người dùng
                      </th>
                    ) : null}
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Tiêu đề
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Tin nhắn
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Token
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
                    <SkeletonRows count={5} colSpan={colCount} />
                  ) : error ? (
                    <ErrorState
                      message={String(error)}
                      onRetry={() => void loadSessions()}
                      colSpan={colCount}
                    />
                  ) : filteredSessions.length === 0 ? (
                    <tr>
                      <td colSpan={colCount} className="px-6 py-12 text-center">
                        <p className="text-body-md text-on-surface-variant">
                          {filterSearch
                            ? "Không tìm thấy phiên phù hợp."
                            : "Chưa có phiên chat nào."}
                        </p>
                      </td>
                    </tr>
                  ) : (
                    filteredSessions.map((session) => {
                      const isExpanded = expandedSessionId === session.id;
                      return (
                        <Fragment key={session.id}>
                          <tr
                            className="cursor-pointer transition-colors hover:bg-surface-container-low/50"
                            onClick={() => handleToggleExpand(session.id)}
                          >
                            {!userId ? (
                              <td className="max-w-[10rem] px-6 py-4">
                                <div className="truncate text-on-surface-variant" title={session.user_email}>
                                  {session.user_email}
                                </div>
                                <Link
                                  href={`/admin/sessions?user_id=${encodeURIComponent(session.user_id)}&user_email=${encodeURIComponent(session.user_email)}`}
                                  className="mt-0.5 inline-block text-xs font-medium text-primary-deep hover:underline"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  Phiên của user này
                                </Link>
                              </td>
                            ) : null}
                            <td
                              className="px-6 py-4 font-medium text-on-surface transition-colors hover:text-primary-deep"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedSession(session);
                              }}
                            >
                              {session.title || (
                                <span className="italic text-on-surface-variant">
                                  (chưa đặt tên)
                                </span>
                              )}
                            </td>
                            <td className="px-6 py-4 text-on-surface-variant">
                              {session.message_count}
                            </td>
                            <td className="px-6 py-4">
                              {session.total_tokens !== null ? (
                                <span className="inline-flex items-center gap-0.5 rounded-full bg-tertiary-container/20 px-2 py-0.5 text-xs text-tertiary">
                                  <Coins className="h-3 w-3" aria-hidden />{" "}
                                  {session.total_tokens.toLocaleString()}
                                </span>
                              ) : (
                                <span className="text-on-surface-variant">—</span>
                              )}
                            </td>
                            <td className="hidden px-6 py-4 text-on-surface-variant md:table-cell">
                              {new Date(session.created_at).toLocaleDateString(undefined, {
                                year: "numeric",
                                month: "short",
                                day: "numeric",
                              })}
                            </td>
                            <td className="hidden px-6 py-4 md:table-cell">
                              <div className="flex flex-wrap gap-2">
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setSelectedSession(session);
                                  }}
                                  className="rounded-lg px-2 py-1 text-xs font-medium text-primary-deep transition-colors hover:bg-surface-container-high"
                                >
                                  Chi tiết
                                </button>
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleToggleExpand(session.id);
                                  }}
                                  className="rounded-lg px-2 py-1 text-xs font-medium text-on-surface-variant transition-colors hover:bg-surface-container-high"
                                >
                                  {isExpanded ? "Ẩn nhanh" : "Xem nhanh"}
                                </button>
                              </div>
                            </td>
                          </tr>
                          {isExpanded ? (
                            <tr>
                              <td colSpan={colCount} className="bg-surface-container-low px-6 py-4">
                                <MessageThread
                                  sessionId={session.id}
                                  onClose={() => setExpandedSessionId(null)}
                                />
                              </td>
                            </tr>
                          ) : null}
                        </Fragment>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {!loading && !error && filteredSessions.length > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Hiển thị{" "}
                  <span className="font-semibold text-on-surface">{skip + 1}</span>–
                  <span className="font-semibold text-on-surface">
                    {Math.min(skip + filteredSessions.length, total)}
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
            <p className="text-on-surface-variant/80">Phiên chat</p>
          </footer>
        </div>
      </div>

      <AdminSessionSheet session={selectedSession} onClose={() => setSelectedSession(null)} />

      {toast ? (
        <div className="fixed bottom-4 right-4 z-50">
          <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />
        </div>
      ) : null}
    </>
  );
}
