"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import {
  ChevronLeft,
  ChevronRight,
  Filter,
  MessagesSquare,
  FileDown,
  Search,
  Trash2,
} from "lucide-react";
import type { Session } from "@/lib/api/types";
import { DeleteSessionConfirmDialog } from "@/components/DeleteSessionConfirmDialog";
import { useSessionsContext } from "@/lib/sessions-context";
import { toast } from "sonner";

const DEFAULT_SESSION_TITLE = "Cuộc trò chuyện mới";
const PAGE_SIZE = 9;

const TAG_RULES: Array<{ re: RegExp; tag: string }> = [
  { re: /giảng viên|đại học|đh/i, tag: "Đại học" },
  { re: /nghỉ|phép|nghỉ phép/i, tag: "Nghỉ phép" },
  { re: /thạc sĩ|tiến sĩ|mở ngành/i, tag: "Đào tạo" },
  { re: /lương|chế độ|phụ cấp/i, tag: "Chế độ" },
  { re: /thông tư|nghị định|quyết định/i, tag: "VBQPPL" },
  { re: /tín chỉ|quy chế đào tạo/i, tag: "Quy chế" },
  { re: /thủ tục|hồ sơ|xét duyệt/i, tag: "Thủ tục" },
  { re: /so sánh|khác biệt/i, tag: "Phân tích" },
];

function tagsFromTitle(title: string): [string, string] {
  const found: string[] = [];
  for (const { re, tag } of TAG_RULES) {
    if (re.test(title) && !found.includes(tag)) found.push(tag);
    if (found.length >= 2) break;
  }
  if (found.length === 0) found.push("Pháp lý GD");
  if (found.length === 1) found.push("Tra cứu");
  return [found[0]!, found[1]!];
}

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** Thời gian tương đối tiếng Việt — gần với mẫu template */
function formatRelativeTimeVi(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  if (diffMs < 0) return d.toLocaleString("vi-VN");

  const sec = Math.floor(diffMs / 1000);
  if (sec < 45) return "Vừa xong";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} phút trước`;

  const hr = Math.floor(min / 60);
  if (hr < 24 && startOfDay(now) === startOfDay(d)) {
    return `${hr} giờ trước`;
  }

  const dayDiff = Math.round(
    (startOfDay(now) - startOfDay(d)) / 86400000
  );
  if (dayDiff === 1) return "Hôm qua";
  if (dayDiff < 7) return `${dayDiff} ngày trước`;
  if (dayDiff < 14) return "1 tuần trước";
  if (dayDiff < 30) return `${Math.floor(dayDiff / 7)} tuần trước`;

  return d.toLocaleDateString("vi-VN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function sessionPreview(s: Session): string {
  const t = s.title?.trim() || "";
  if (!t || t === DEFAULT_SESSION_TITLE) {
    return "Phiên trò chuyện lưu trong hệ thống — mở để xem tin nhắn và nguồn trích dẫn.";
  }
  return `Cập nhật lần cuối: ${new Date(s.updated_at).toLocaleString("vi-VN")}. Mở phiên để đọc toàn bộ nội dung và nguồn tra cứu.`;
}

type TimeFilter = "all" | "today" | "week" | "month";

function passesTimeFilter(s: Session, f: TimeFilter): boolean {
  if (f === "all") return true;
  const t = new Date(s.updated_at).getTime();
  const now = Date.now();
  const startToday = startOfDay(new Date());
  if (f === "today") return t >= startToday;
  if (f === "week") return now - t <= 7 * 86400000;
  if (f === "month") return now - t <= 30 * 86400000;
  return true;
}

const MAX_PAGE_BUTTONS = 7;

function visiblePageIndices(pageCount: number, current: number): number[] {
  if (pageCount <= MAX_PAGE_BUTTONS) {
    return Array.from({ length: pageCount }, (_, i) => i);
  }
  const span = MAX_PAGE_BUTTONS;
  let start = Math.max(0, current - Math.floor(span / 2));
  let end = start + span - 1;
  if (end > pageCount - 1) {
    end = pageCount - 1;
    start = Math.max(0, end - span + 1);
  }
  return Array.from({ length: end - start + 1 }, (_, i) => start + i);
}

export default function ChatHistoryPage() {
  const router = useRouter();
  const pathname = usePathname();
  const { sessions, loading, error, refetch, removeSession } =
    useSessionsContext();

  const [query, setQuery] = useState("");
  const [timeFilter, setTimeFilter] = useState<TimeFilter>("all");
  const [page, setPage] = useState(0);

  const [sessionPendingDelete, setSessionPendingDelete] = useState<Session | null>(
    null
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sessions
      .filter((s) => passesTimeFilter(s, timeFilter))
      .filter((s) => !q || s.title.toLowerCase().includes(q));
  }, [sessions, query, timeFilter]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount - 1);

  useEffect(() => {
    setPage((p) => (p > pageCount - 1 ? Math.max(0, pageCount - 1) : p));
  }, [pageCount]);
  const pageSlice = useMemo(() => {
    const start = safePage * PAGE_SIZE;
    return filtered.slice(start, start + PAGE_SIZE);
  }, [filtered, safePage]);

  async function confirmDeleteHistorySession() {
    if (!sessionPendingDelete) return;
    const sessionId = sessionPendingDelete.id;
    try {
      const res = await fetch(
        `/api/proxy/api/sessions/${encodeURIComponent(sessionId)}`,
        { method: "DELETE", credentials: "include" }
      );
      if (!res.ok && res.status !== 204) {
        toast.error("Không xóa được cuộc trò chuyện");
        throw new Error("delete_session_failed");
      }
      removeSession(sessionId);
      void refetch();
      const chatHref = `/chat/${encodeURIComponent(sessionId)}`;
      if (pathname === chatHref || pathname.startsWith(`${chatHref}/`)) {
        router.push("/chat");
      }
      toast.success("Đã xóa cuộc trò chuyện");
    } catch (e) {
      if (e instanceof Error && e.message === "delete_session_failed") {
        throw e;
      }
      console.error("[history] delete failed", e);
      toast.error("Không xóa được cuộc trò chuyện");
      throw e instanceof Error ? e : new Error("delete_session_failed");
    }
  }

  return (
    <div className="relative flex h-full min-h-0 min-w-0 max-w-full flex-col overflow-x-hidden overflow-y-hidden">
      <div
        className="pointer-events-none absolute inset-0 overflow-hidden"
        aria-hidden
      >
        <div className="absolute left-[-4%] top-[-6%] h-[32%] w-[36%] rounded-full bg-primary/8 blur-[100px]" />
        <div className="absolute bottom-[-8%] right-[-4%] h-[36%] w-[42%] rounded-full bg-secondary-container/15 blur-[110px]" />
      </div>

      <div className="relative min-h-0 min-w-0 flex-1 overflow-y-auto overflow-x-hidden">
        <div className="mx-auto max-w-[1280px] space-y-8 px-4 py-6 md:px-10 md:py-8">
          {/* Header + search — template */}
          <div className="flex flex-col items-start justify-between gap-4 md:flex-row md:items-center">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">
                Lịch sử tư vấn
              </h1>
              <p className="font-body-md text-body-md mt-1 text-on-surface-variant">
                Quản lý và tra cứu các cuộc trò chuyện trước đây
              </p>
            </div>
            <div className="flex w-full flex-col gap-3 sm:flex-row md:w-auto">
              <div className="relative w-full md:w-80">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-outline"
                  aria-hidden
                />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                  placeholder="Tìm kiếm trong lịch sử..."
                  className="font-body-md w-full rounded-xl border border-outline-variant/50 bg-surface-container-highest/50 py-2.5 pl-10 pr-4 text-body-md text-on-surface outline-none transition-all placeholder:text-outline focus:border-primary focus:bg-surface-container-lowest/80 focus:ring-1 focus:ring-primary"
                />
              </div>
              <div className="relative w-full sm:min-w-[12rem] md:w-auto">
                <div className="pointer-events-none absolute left-3 top-1/2 flex -translate-y-1/2 items-center text-on-surface-variant">
                  <Filter className="size-4" aria-hidden />
                </div>
                <select
                  value={timeFilter}
                  onChange={(e) => {
                    setTimeFilter(e.target.value as TimeFilter);
                    setPage(0);
                  }}
                  aria-label="Lọc theo thời gian"
                  className="font-body-md flex min-h-[44px] w-full cursor-pointer appearance-none items-center rounded-xl border border-outline-variant/50 bg-surface-container-highest/50 py-2.5 pl-10 pr-8 text-body-md text-on-surface outline-none transition-all hover:bg-surface-container-lowest/80 focus:border-primary focus:ring-1 focus:ring-primary md:min-w-[12rem]"
                >
                  <option value="all">Tất cả thời gian</option>
                  <option value="today">Hôm nay</option>
                  <option value="week">7 ngày gần đây</option>
                  <option value="month">30 ngày gần đây</option>
                </select>
              </div>
            </div>
          </div>

          {loading ? (
            <p className="text-sm text-on-surface-variant">Đang tải…</p>
          ) : error ? (
            <div className="glass-card rounded-2xl p-6 text-sm text-error">
              Không tải được danh sách.{" "}
              <button
                type="button"
                onClick={() => void refetch()}
                className="font-semibold underline"
              >
                Thử lại
              </button>
            </div>
          ) : filtered.length === 0 ? (
            <div className="glass-card mx-auto max-w-lg rounded-2xl border border-white/40 bg-white/50 p-10 text-center shadow-md shadow-primary/5 backdrop-blur-xl">
              <MessagesSquare
                className="mx-auto mb-4 size-12 text-primary"
                strokeWidth={1.25}
              />
              <p className="text-on-surface-variant">
                {sessions.length === 0 ? (
                  <>
                    Chưa có hội thoại. Bắt đầu từ{" "}
                    <Link
                      href="/chat"
                      className="font-semibold text-primary-deep underline"
                    >
                      Hội thoại mới
                    </Link>
                    .
                  </>
                ) : (
                  <>
                    Không có kết quả khớp bộ lọc hoặc từ khóa.{" "}
                    <button
                      type="button"
                      className="font-semibold text-primary-deep underline"
                      onClick={() => {
                        setQuery("");
                        setTimeFilter("all");
                        setPage(0);
                      }}
                    >
                      Xóa bộ lọc
                    </button>
                  </>
                )}
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
                {pageSlice.map((s: Session) => {
                  const [tagPrimary, tagSecondary] = tagsFromTitle(s.title);
                  return (
                    <article
                      key={s.id}
                      className="group flex flex-col rounded-2xl border border-white/40 bg-white/60 p-4 shadow-md shadow-primary/5 backdrop-blur-xl transition-all hover:-translate-y-1 hover:shadow-lg hover:shadow-primary/10"
                    >
                      <div className="mb-3 flex items-start justify-between gap-2">
                        <div className="flex min-w-0 flex-1 items-start gap-2">
                          <span className="flex shrink-0 rounded-lg bg-primary/10 p-2 text-primary">
                            <MessagesSquare className="size-5" aria-hidden />
                          </span>
                          <h2 className="line-clamp-2 text-[18px] font-bold leading-snug text-on-surface transition-colors group-hover:text-primary">
                            {s.title}
                          </h2>
                        </div>
                        <span className="shrink-0 text-[12px] whitespace-nowrap text-outline">
                          {formatRelativeTimeVi(s.updated_at)}
                        </span>
                      </div>
                      <p className="mb-4 line-clamp-2 flex-1 font-legal-sm text-legal-sm text-on-surface-variant">
                        {sessionPreview(s)}
                      </p>
                      <div className="mb-4 flex flex-wrap gap-2">
                        <span className="text-label-caps rounded-md bg-secondary-container px-2 py-1 font-semibold uppercase tracking-wide text-on-secondary-container">
                          {tagPrimary}
                        </span>
                        <span className="text-label-caps rounded-md bg-surface-container-high px-2 py-1 font-semibold uppercase tracking-wide text-on-surface-variant">
                          {tagSecondary}
                        </span>
                      </div>
                      <div className="mt-auto flex gap-2 border-t border-outline-variant/20 pt-4">
                        <Link
                          href={`/chat/${encodeURIComponent(s.id)}`}
                          className="flex-1 rounded-lg py-2 text-center font-legal-sm font-semibold text-primary transition-colors hover:bg-primary/5"
                        >
                          Xem lại
                        </Link>
                        <button
                          type="button"
                          onClick={() => setSessionPendingDelete(s)}
                          className="flex size-10 items-center justify-center rounded-lg text-outline transition-colors hover:bg-error-container/50 hover:text-error"
                          title="Xóa"
                        >
                          <Trash2 className="size-4" />
                        </button>
                        <button
                          type="button"
                          disabled
                          className="flex size-10 cursor-not-allowed items-center justify-center rounded-lg text-outline opacity-45"
                          title="Xuất PDF (sắp ra mắt)"
                        >
                          <FileDown className="size-4" />
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>

              {pageCount > 1 && (
                <div className="flex justify-center gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    disabled={safePage <= 0}
                    className="flex size-10 items-center justify-center rounded-lg border border-outline-variant text-outline transition-colors hover:bg-surface-container-high disabled:opacity-40"
                    aria-label="Trang trước"
                  >
                    <ChevronLeft className="size-5" />
                  </button>
                  {visiblePageIndices(pageCount, safePage).map((i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setPage(i)}
                      className={`flex size-10 items-center justify-center rounded-lg font-bold transition-colors ${
                        i === safePage
                          ? "bg-primary text-on-primary"
                          : "border border-outline-variant text-on-surface-variant hover:bg-surface-container-high"
                      }`}
                    >
                      {i + 1}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() =>
                      setPage((p) => Math.min(pageCount - 1, p + 1))
                    }
                    disabled={safePage >= pageCount - 1}
                    className="flex size-10 items-center justify-center rounded-lg border border-outline-variant text-outline transition-colors hover:bg-surface-container-high disabled:opacity-40"
                    aria-label="Trang sau"
                  >
                    <ChevronRight className="size-5" />
                  </button>
                </div>
              )}
            </>
          )}

          <footer className="border-t border-outline-variant/20 pt-6 font-legal-sm text-on-surface-variant">
            <p>
              {filtered.length} cuộc trò chuyện
              {query.trim() || timeFilter !== "all"
                ? " (sau lọc)"
                : ""}
              {sessions.length > 0 ? ` · ${sessions.length} tổng` : ""}
            </p>
          </footer>
        </div>
      </div>

      <DeleteSessionConfirmDialog
        open={sessionPendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setSessionPendingDelete(null);
        }}
        sessionTitle={sessionPendingDelete?.title}
        onConfirm={confirmDeleteHistorySession}
      />
    </div>
  );
}
