"use client";

import { useCallback, useEffect, useState, Fragment } from "react";
import { useSearchParams } from "next/navigation";
import { ThumbsUp, ThumbsDown, Coins, ChevronLeft, ChevronRight } from "lucide-react";
import {
  ThreadMessageBody,
  ThreadViewToggle,
  type ThreadContentView,
} from "@/components/admin/AdminThreadContent";
import { SkeletonRows, ErrorState, AdminFilterBar, CopyButton } from "@/components/shared";
import { getFeedback, getSessionMessages, type AdminFeedbackEntry, type AdminMessageDetail } from "@/lib/admin-api";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet";

// ---------------------------------------------------------------------------
// Role badge
// ---------------------------------------------------------------------------

function RoleBadge({ role }: { role: string }) {
  const styles: Record<string, string> = {
    user: "bg-primary-container/15 text-primary-deep",
    assistant: "bg-secondary-container/20 text-on-secondary-container",
    system: "bg-tertiary-container/15 text-tertiary",
  };
  const cls = styles[role] ?? "bg-surface-container text-on-surface-variant";
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      {role}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Feedback icon
// ---------------------------------------------------------------------------

function FeedbackIcon({ feedback }: { feedback: number | null }) {
  if (feedback === null || feedback === undefined)
    return <span className="text-xs text-on-surface-variant">—</span>;
  if (feedback === 1) return <ThumbsUp className="h-4 w-4 text-secondary" />;
  if (feedback === -1) return <ThumbsDown className="h-4 w-4 text-error" />;
  return <span className="text-xs text-on-surface-variant">—</span>;
}

// ---------------------------------------------------------------------------
// Expanded row content
// ---------------------------------------------------------------------------

function ExpandedRow({ entry }: { entry: AdminFeedbackEntry }) {
  return (
    <tr>
      <td colSpan={6} className="bg-surface-container-low px-6 py-4">
        <div className="rounded-xl border border-outline-variant">
          <div className="border-b border-outline-variant px-4 py-2">
            <span className="text-xs font-medium text-on-surface-variant">Nội dung đầy đủ</span>
          </div>
          <div
            className="max-h-80 overflow-y-auto px-4 py-3 text-sm text-on-surface"
            style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
          >
            {entry.content || <span className="italic text-on-surface-variant">(trống)</span>}
          </div>
          {entry.feedback !== null && entry.feedback !== undefined && (
            <div className="border-t border-outline-variant px-4 py-2 text-xs text-on-surface-variant">
              Phản hồi:{" "}
              <span className="font-medium">
                {entry.feedback === 1 ? "Tích cực" : "Tiêu cực"}
              </span>
            </div>
          )}
          {entry.feedback_text?.trim() ? (
            <div className="border-t border-outline-variant px-4 py-2 text-xs">
              <span className="font-medium text-on-surface-variant">Ghi chú: </span>
              <p className="mt-1 whitespace-pre-wrap break-words text-on-surface">
                {entry.feedback_text.trim()}
              </p>
            </div>
          ) : null}
        </div>
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Feedback Sheet with conversation thread
// ---------------------------------------------------------------------------

function FeedbackSheet({
  entry,
  onClose,
}: {
  entry: AdminFeedbackEntry | null;
  onClose: () => void;
}) {
  const [messages, setMessages] = useState<AdminMessageDetail[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threadView, setThreadView] = useState<ThreadContentView>("markdown");

  useEffect(() => {
    if (!entry?.session_id) return;
    setLoading(true);
    setError(null);
    setMessages([]);
    setThreadView("markdown");
    getSessionMessages(entry.session_id)
      .then((msgs) => setMessages(msgs ?? []))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, [entry?.session_id, entry?.message_id]);

  return (
    <Sheet open={!!entry} onOpenChange={(open) => !open && onClose()}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>Chi tiết phản hồi</SheetTitle>
          <SheetDescription>
            {entry
              ? `Tin nhắn ${entry.message_id.slice(0, 8)}…`
              : "Đang tải…"}
          </SheetDescription>
        </SheetHeader>
        {entry && (
          <div className="flex flex-col gap-4 overflow-y-auto px-4 py-4" style={{ maxHeight: "calc(100vh - 10rem)" }}>
            {/* Metadata section */}
            <div className="glass-card space-y-2 rounded-2xl p-3 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Người dùng</span>
                <span className="text-on-surface">{entry.user_email}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Phiên</span>
                <span className="font-mono text-xs text-on-surface">
                  {entry.session_id}
                </span>
                <CopyButton text={entry.session_id} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Vai trò</span>
                <RoleBadge role={entry.role} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Phản hồi</span>
                {entry.feedback === 1 ? (
                  <span className="flex items-center gap-1 text-secondary">
                    <ThumbsUp className="h-4 w-4" /> Tích cực
                  </span>
                ) : entry.feedback === -1 ? (
                  <span className="flex items-center gap-1 text-error">
                    <ThumbsDown className="h-4 w-4" /> Tiêu cực
                  </span>
                ) : (
                  <span className="text-on-surface-variant">Không có</span>
                )}
              </div>
              {entry.feedback_text?.trim() ? (
                <div className="border-t border-outline-variant/30 pt-2">
                  <p className="text-xs font-medium text-on-surface-variant">Ghi chú kèm phản hồi</p>
                  <p className="mt-1 whitespace-pre-wrap break-words text-on-surface">
                    {entry.feedback_text.trim()}
                  </p>
                </div>
              ) : null}
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Tạo lúc</span>
                <span className="text-on-surface">
                  {new Date(entry.created_at).toLocaleString()}
                </span>
              </div>
            </div>

            {/* Conversation thread */}
            <div className="glass-card rounded-2xl p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-medium uppercase tracking-wide text-on-surface-variant">
                  Luồng hội thoại
                </div>
                <ThreadViewToggle value={threadView} onChange={setThreadView} />
              </div>
              {loading ? (
                <div className="space-y-3">
                  {Array.from({ length: 3 }).map((_, i) => (
                    <div key={i} className="animate-pulse space-y-1">
                      <div className="h-3 w-24 rounded bg-surface-container-high" />
                      <div className="h-12 w-full rounded bg-surface-container" />
                    </div>
                  ))}
                </div>
              ) : error ? (
                <div className="text-sm text-error">
                  Không thể tải hội thoại: {error}
                  <button
                    onClick={() => {
                      if (!entry) return;
                      setLoading(true);
                      setError(null);
                      getSessionMessages(entry.session_id)
                        .then((msgs) => setMessages(msgs ?? []))
                        .catch((err) => setError(err instanceof Error ? err.message : String(err)))
                        .finally(() => setLoading(false));
                    }}
                    className="ml-2 text-primary-deep underline hover:no-underline"
                  >
                    Thử lại
                  </button>
                </div>
              ) : messages.length === 0 ? (
                <div className="text-sm text-on-surface-variant italic">
                  Không tìm thấy tin nhắn nào cho phiên này.
                </div>
              ) : (
                <div className="space-y-2" style={{ maxHeight: "40rem", overflowY: "auto" }}>
                  {messages.map((msg) => {
                    const isFeedbackMessage = msg.id === entry.message_id;
                    return (
                      <div
                        key={msg.id}
                        className={`rounded-lg border p-3 transition-colors ${
                          isFeedbackMessage
                            ? "border-primary-deep bg-primary-container/5"
                            : "border-outline-variant bg-surface-container-low/50"
                        }`}
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <RoleBadge role={msg.role} />
                          <span className="text-xs text-on-surface-variant">
                            {new Date(msg.created_at).toLocaleTimeString()}
                          </span>
                          {msg.role === "assistant" && (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-tertiary-container/20 px-2 py-0.5 text-xs text-tertiary">
                              <Coins className="h-3 w-3" />{" "}
                              {msg.prompt_tokens + msg.completion_tokens}
                            </span>
                          )}
                          {msg.feedback === "positive" && (
                            <ThumbsUp className="h-3 w-3 text-secondary" />
                          )}
                          {msg.feedback === "negative" && (
                            <ThumbsDown className="h-3 w-3 text-error" />
                          )}
                        </div>
                        {msg.tool_calls !== null && msg.tool_calls !== undefined && (
                          <div className="mt-1 rounded bg-surface-container px-2 py-1 text-xs text-on-surface-variant">
                            Công cụ: {JSON.stringify(msg.tool_calls).slice(0, 120)}
                            {JSON.stringify(msg.tool_calls).length > 120 ? "…" : ""}
                          </div>
                        )}
                        {msg.feedback_text?.trim() ? (
                          <div className="mt-1.5 rounded-md border border-secondary-container/35 bg-secondary-container/10 px-2 py-1.5 text-xs text-on-secondary-container">
                            <span className="font-semibold">Ghi chú phản hồi: </span>
                            <span className="whitespace-pre-wrap break-words">{msg.feedback_text.trim()}</span>
                          </div>
                        ) : null}
                        <div className="mt-1.5 min-w-0">
                          <ThreadMessageBody content={msg.content ?? ""} view={threadView} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

const DEFAULT_LIMIT = 20;

export default function AdminFeedbackPage() {
  const searchParams = useSearchParams();

  const skipParam = Number(searchParams.get("skip") ?? "0");
  const feedbackParam = searchParams.get("feedback_value") ?? "";
  const searchParam = searchParams.get("search") ?? "";

  const [entries, setEntries] = useState<AdminFeedbackEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(skipParam);
  const [filterSearch, setFilterSearch] = useState(searchParam);
  const [filterFeedback, setFilterFeedback] = useState(
    feedbackParam === "1" ? "1" : feedbackParam === "-1" ? "-1" : ""
  );

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedEntry, setSelectedEntry] = useState<AdminFeedbackEntry | null>(null);

  const fetchFeedback = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getFeedback(skip, DEFAULT_LIMIT, filterFeedback || undefined, filterSearch || undefined);
      setEntries(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [skip, filterFeedback, filterSearch]);

  useEffect(() => {
    fetchFeedback();
  }, [fetchFeedback]);

  const handleToggle = (message_id: string) => {
    setExpandedId((prev) => (prev === message_id ? null : message_id));
  };

  const handleClear = () => {
    setFilterSearch("");
    setFilterFeedback("");
    setSkip(0);
  };

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div>
            <h1 className="text-headline-xl font-bold text-on-surface">Phản hồi</h1>
            <p className="text-body-md mt-1 text-on-surface-variant">
              <span className="font-semibold text-on-surface">{total}</span> phản hồi
            </p>
          </div>

          <AdminFilterBar
            search={filterSearch}
            onSearchChange={(v) => {
              setFilterSearch(v);
              setSkip(0);
            }}
            searchPlaceholder="Tìm kiếm nội dung..."
            onClear={handleClear}
          >
            <div>
              <label className="mb-1 block text-xs font-medium text-on-surface-variant">Phản hồi</label>
              <select
                value={filterFeedback}
                onChange={(e) => {
                  setFilterFeedback(e.target.value);
                  setSkip(0);
                }}
                className="admin-input"
              >
                <option value="">Tất cả</option>
                <option value="1">Tích cực</option>
                <option value="-1">Tiêu cực</option>
              </select>
            </div>
          </AdminFilterBar>

          <div className="glass-card flex min-h-[280px] flex-col overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-outline-variant/50 bg-surface-container-lowest/50">
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Thời gian
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Người dùng
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Phiên
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Vai trò
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Xem trước nội dung
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Phản hồi
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {loading ? (
                    <SkeletonRows count={8} colSpan={6} />
                  ) : error ? (
                    <ErrorState message={String(error)} onRetry={fetchFeedback} colSpan={6} />
                  ) : entries.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-6 py-12 text-center text-body-md text-on-surface-variant">
                        Chưa có phản hồi nào.
                      </td>
                    </tr>
                  ) : (
                    entries.map((entry) => {
                      const isExpanded = expandedId === entry.message_id;
                      const contentPreview =
                        entry.content.length > 200 ? entry.content.slice(0, 200) + "…" : entry.content;
                      return (
                        <Fragment key={entry.message_id}>
                          <tr
                            className="cursor-pointer transition-colors hover:bg-surface-container-low/50"
                            onClick={() => handleToggle(entry.message_id)}
                          >
                            <td className="whitespace-nowrap px-6 py-4 text-on-surface-variant">
                              {new Date(entry.created_at).toLocaleDateString(undefined, {
                                year: "numeric",
                                month: "short",
                                day: "numeric",
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                            </td>
                            <td className="px-6 py-4 text-on-surface-variant">
                              <div className="max-w-32 truncate" title={entry.user_email}>
                                {entry.user_email}
                              </div>
                            </td>
                            <td className="px-6 py-4 font-mono text-xs text-on-surface-variant">
                              <div className="max-w-24 truncate" title={entry.session_id}>
                                {entry.session_id}
                              </div>
                            </td>
                            <td className="px-6 py-4">
                              <RoleBadge role={entry.role} />
                            </td>
                            <td
                              className="max-w-xs px-6 py-4 text-on-surface transition-colors hover:text-primary-deep"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedEntry(entry);
                              }}
                            >
                              <div className="max-w-xs truncate" title={entry.content}>
                                {contentPreview || <span className="italic">(trống)</span>}
                              </div>
                            </td>
                            <td className="px-6 py-4">
                              <FeedbackIcon feedback={entry.feedback} />
                            </td>
                          </tr>
                          {isExpanded && <ExpandedRow entry={entry} />}
                        </Fragment>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {!loading && !error && entries.length > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Hiển thị <span className="font-semibold text-on-surface">{skip + 1}</span>–
                  <span className="font-semibold text-on-surface">
                    {Math.min(skip + entries.length, total)}
                  </span>{" "}
                  trong tổng số <span className="font-semibold text-on-surface">{total}</span>
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSkip((s) => Math.max(0, s - DEFAULT_LIMIT))}
                    disabled={skip === 0}
                    className="rounded-lg border border-outline-variant p-2 text-on-surface-variant transition-colors hover:bg-surface-container-low disabled:opacity-50"
                    aria-label="Trang trước"
                  >
                    <ChevronLeft className="size-4" aria-hidden />
                  </button>
                  <button
                    type="button"
                    onClick={() => setSkip((s) => s + DEFAULT_LIMIT)}
                    disabled={skip + DEFAULT_LIMIT >= total}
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
            <p className="text-on-surface-variant/80">Phản hồi người dùng</p>
          </footer>
        </div>
      </div>

      <FeedbackSheet entry={selectedEntry} onClose={() => setSelectedEntry(null)} />
    </>
  );
}
