"use client";

import { useEffect, useState } from "react";
import { Coins, ThumbsUp, ThumbsDown } from "lucide-react";
import {
  getSessionDetail,
  getSessionMessages,
  type AdminSessionListItem,
  type AdminSessionDetail,
  type AdminMessageDetail,
} from "@/lib/admin-api";
import { CopyButton } from "@/components/shared";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import {
  ThreadMessageBody,
  ThreadViewToggle,
  type ThreadContentView,
} from "@/components/admin/AdminThreadContent";

export function RoleBadge({ role }: { role: string }) {
  const styles: Record<string, string> = {
    user: "bg-primary-container/15 text-primary-deep dark:bg-primary-fixed/25 dark:text-on-primary-fixed",
    assistant:
      "bg-secondary-container/20 text-on-secondary-container dark:bg-secondary/25 dark:text-on-secondary",
    tool: "bg-tertiary-container/15 text-tertiary dark:bg-tertiary-fixed/25 dark:text-on-tertiary-fixed",
  };
  const cls =
    styles[role] ??
    "bg-surface-container text-on-surface-variant dark:bg-surface-container-high dark:text-on-surface-variant";
  const label = { user: "Người dùng", assistant: "Trợ lý", tool: "Công cụ" }[role] ??
    role.charAt(0).toUpperCase() + role.slice(1);
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      {label}
    </span>
  );
}

export function TokenBadge({ message }: { message: AdminMessageDetail }) {
  const { prompt_tokens, completion_tokens, total_tokens } = message;
  if (total_tokens === null && prompt_tokens === 0 && completion_tokens === 0) {
    return <span className="text-xs text-on-surface-variant">—</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5 rounded-full bg-tertiary-container/20 px-2 py-0.5 text-xs text-tertiary">
      <Coins className="h-3 w-3" /> {prompt_tokens + completion_tokens} token
    </span>
  );
}

export function FeedbackIndicator({ feedback }: { feedback: string | null }) {
  if (!feedback) return null;
  if (feedback === "positive") return <ThumbsUp className="h-4 w-4 text-secondary" />;
  if (feedback === "negative") return <ThumbsDown className="h-4 w-4 text-error" />;
  return null;
}

/**
 * Slide-over: session metadata + full message thread (admin).
 */
export function AdminSessionSheet({
  session,
  onClose,
}: {
  session: AdminSessionListItem | null;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<AdminSessionDetail | null>(null);
  const [messages, setMessages] = useState<AdminMessageDetail[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threadView, setThreadView] = useState<ThreadContentView>("markdown");

  useEffect(() => {
    if (!session?.id) return;
    setLoading(true);
    setError(null);
    setMessages([]);
    setDetail(null);
    setThreadView("markdown");
    Promise.allSettled([
      getSessionDetail(session.id),
      getSessionMessages(session.id),
    ]).then(([detailResult, messagesResult]) => {
      if (detailResult.status === "fulfilled") {
        setDetail(detailResult.value);
      }
      if (messagesResult.status === "fulfilled") {
        setMessages(messagesResult.value ?? []);
      } else {
        setError(
          messagesResult.reason instanceof Error
            ? messagesResult.reason.message
            : String(messagesResult.reason)
        );
      }
      setLoading(false);
    });
  }, [session?.id]);

  const meta = detail ?? session;

  return (
    <Sheet open={!!session} onOpenChange={(open) => !open && onClose()}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>{session?.title || "(chưa đặt tên)"}</SheetTitle>
          <SheetDescription>
            {session ? `Phiên ${session.id.slice(0, 8)}…` : "Đang tải…"}
          </SheetDescription>
        </SheetHeader>
        {session && (
          <div
            className="flex flex-col gap-4 overflow-y-auto px-4 py-4"
            style={{ maxHeight: "calc(100vh - 10rem)" }}
          >
            <div className="glass-card space-y-2 rounded-2xl p-3 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Người dùng</span>
                <span className="text-on-surface">{session.user_email}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="shrink-0 text-on-surface-variant">Phiên</span>
                <span className="min-w-0 break-all font-mono text-xs text-on-surface">
                  {session.id}
                </span>
                <CopyButton text={session.id} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Tin nhắn</span>
                <span className="text-on-surface">
                  {meta?.message_count ?? session.message_count}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Tổng token</span>
                <span className="text-on-surface">
                  {(meta?.total_tokens ?? session.total_tokens)?.toLocaleString() ?? "—"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Ngày tạo</span>
                <span className="text-on-surface">
                  {new Date(meta?.created_at ?? session.created_at).toLocaleString()}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-on-surface-variant">Cập nhật</span>
                <span className="text-on-surface">
                  {new Date(meta?.updated_at ?? session.updated_at).toLocaleString()}
                </span>
              </div>
            </div>

            <div className="glass-card rounded-2xl p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-medium uppercase tracking-wide text-on-surface-variant">
                  Luồng tin nhắn
                </div>
                {!loading && !error && messages.length > 0 ? (
                  <ThreadViewToggle value={threadView} onChange={setThreadView} />
                ) : null}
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
                  Không thể tải tin nhắn: {error}
                  <button
                    type="button"
                    onClick={() => {
                      if (!session) return;
                      setLoading(true);
                      setError(null);
                      getSessionMessages(session.id)
                        .then((msgs) => setMessages(msgs ?? []))
                        .catch((err) =>
                          setError(err instanceof Error ? err.message : String(err))
                        )
                        .finally(() => setLoading(false));
                    }}
                    className="ml-2 text-primary-deep underline hover:no-underline"
                  >
                    Thử lại
                  </button>
                </div>
              ) : messages.length === 0 ? (
                <div className="text-sm italic text-on-surface-variant">
                  Không có tin nhắn trong phiên này.
                </div>
              ) : (
                <div className="space-y-2" style={{ maxHeight: "40rem", overflowY: "auto" }}>
                  {messages.map((msg) => (
                    <div
                      key={msg.id}
                      className="rounded-lg border border-outline-variant bg-surface-container-low/50 p-3"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <RoleBadge role={msg.role} />
                        <span className="text-xs text-on-surface-variant">
                          {new Date(msg.created_at).toLocaleTimeString()}
                        </span>
                        {msg.role === "assistant" && <TokenBadge message={msg} />}
                        <FeedbackIndicator feedback={msg.feedback} />
                      </div>
                      {msg.tool_calls !== null && msg.tool_calls !== undefined && (
                        <div className="mt-1 rounded bg-surface-container px-2 py-1 text-xs text-on-surface-variant">
                          Tool: {JSON.stringify(msg.tool_calls).slice(0, 120)}
                          {JSON.stringify(msg.tool_calls).length > 120 ? "…" : ""}
                        </div>
                      )}
                      {msg.feedback_text?.trim() ? (
                        <div className="mt-1.5 rounded-md border border-secondary-container/35 bg-secondary-container/10 px-2 py-1.5 text-xs text-on-secondary-container">
                          <span className="font-semibold">Ghi chú phản hồi: </span>
                          <span className="whitespace-pre-wrap break-words">
                            {msg.feedback_text.trim()}
                          </span>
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
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
