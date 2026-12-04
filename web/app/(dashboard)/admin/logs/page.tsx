"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { SkeletonRows, ErrorState, AdminFilterBar, CopyButton, JsonBlock } from "@/components/shared";
import { getLogs, type AdminLogEntry } from "@/lib/admin-api";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet";

/** Backend may return Java-style timestamps: "2026-05-10 10:21:57,699". */
function parseLogTimestamp(raw: string): Date {
  const trimmed = raw.trim();
  const normalized = trimmed.includes("T")
    ? trimmed
    : trimmed.replace(" ", "T").replace(",", ".");
  return new Date(normalized);
}

function formatLogDateTime(raw: string): string {
  const d = parseLogTimestamp(raw);
  if (Number.isNaN(d.getTime())) {
    return raw;
  }
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

// ---------------------------------------------------------------------------
// Level badge
// ---------------------------------------------------------------------------

function LevelBadge({ level }: { level: string }) {
  const styles: Record<string, string> = {
    INFO: "bg-primary-container/20 text-primary-deep",
    WARNING: "bg-tertiary-container/20 text-tertiary",
    ERROR: "bg-error-container/40 text-error",
    DEBUG: "bg-surface-container text-on-surface-variant",
  };
  const cls = styles[level] ?? "bg-surface-container text-on-surface-variant";
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      {level}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Expanded row: formatted JSON log entry
// ---------------------------------------------------------------------------

function ExpandedRow({ entry }: { entry: AdminLogEntry }) {
  return (
    <tr>
      <td colSpan={4} className="bg-surface-container-low px-6 py-4">
        <div className="rounded-xl border border-outline-variant">
          <div className="border-b border-outline-variant px-4 py-2">
            <span className="text-xs font-medium text-on-surface-variant">Mục nhật ký đầy đủ</span>
          </div>
          <pre
            className="max-h-80 overflow-y-auto px-4 py-3 font-mono text-xs text-on-surface"
            style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
          >
            {JSON.stringify(entry, null, 2)}
          </pre>
        </div>
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

const DEFAULT_LIMIT = 50;

export default function AdminLogsPage() {
  const [entries, setEntries] = useState<AdminLogEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [filterSearch, setFilterSearch] = useState("");
  const [filterLevel, setFilterLevel] = useState("");
  const [filterRequestId, setFilterRequestId] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);
  const [selectedEntry, setSelectedEntry] = useState<AdminLogEntry | null>(null);

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getLogs(
        skip,
        DEFAULT_LIMIT,
        filterLevel || undefined,
        filterRequestId || undefined,
        filterSearch || undefined
      );
      setEntries(data.entries);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [skip, filterLevel, filterRequestId, filterSearch]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  const handleToggle = (idx: number) => {
    setExpandedIdx((prev) => (prev === idx ? null : idx));
  };

  const handleClear = () => {
    setFilterSearch("");
    setFilterLevel("");
    setFilterRequestId("");
    setSkip(0);
  };

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div>
            <h1 className="text-headline-xl font-bold text-on-surface">Nhật ký ứng dụng</h1>
            <p className="text-body-md mt-1 text-on-surface-variant">
              <span className="font-semibold text-on-surface">{total}</span> mục nhật ký
            </p>
          </div>

          <AdminFilterBar
            search={filterSearch}
            onSearchChange={(v) => {
              setFilterSearch(v);
              setSkip(0);
            }}
            searchPlaceholder="Tìm kiếm thông báo..."
            onClear={handleClear}
          >
            <div>
              <label className="mb-1 block text-xs font-medium text-on-surface-variant">Mức</label>
              <select
                value={filterLevel}
                onChange={(e) => {
                  setFilterLevel(e.target.value);
                  setSkip(0);
                }}
                className="admin-input"
              >
                <option value="">Tất cả</option>
                <option value="INFO">INFO</option>
                <option value="WARNING">WARNING</option>
                <option value="ERROR">ERROR</option>
                <option value="DEBUG">DEBUG</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-on-surface-variant">ID yêu cầu</label>
              <input
                type="text"
                value={filterRequestId}
                onChange={(e) => {
                  setFilterRequestId(e.target.value);
                  setSkip(0);
                }}
                placeholder="request-id-..."
                className="admin-input w-44"
              />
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
                      Mức
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      ID yêu cầu
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Thông báo
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {loading ? (
                    <SkeletonRows count={8} colSpan={4} />
                  ) : error ? (
                    <ErrorState message={String(error)} onRetry={fetchLogs} colSpan={4} />
                  ) : entries.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-6 py-12 text-center text-body-md text-on-surface-variant">
                        Không có mục nhật ký nào.
                      </td>
                    </tr>
                  ) : (
                    entries.map((entry, idx) => {
                      const isExpanded = expandedIdx === idx;
                      const messagePreview =
                        entry.message.length > 120 ? entry.message.slice(0, 120) + "…" : entry.message;
                      return (
                        <Fragment key={`${skip}-${idx}-${entry.timestamp}-${entry.request_id ?? ""}`}>
                          <tr
                            className="cursor-pointer transition-colors hover:bg-surface-container-low/50"
                            onClick={() => handleToggle(idx)}
                          >
                            <td className="whitespace-nowrap px-6 py-4 text-on-surface-variant">
                              {formatLogDateTime(entry.timestamp)}
                            </td>
                            <td className="px-6 py-4">
                              <LevelBadge level={entry.level} />
                            </td>
                            <td className="px-6 py-4 font-mono text-xs text-on-surface-variant">
                              {entry.request_id ?? "—"}
                            </td>
                            <td
                              className="max-w-md px-6 py-4 text-on-surface transition-colors hover:text-primary-deep"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedEntry(entry);
                              }}
                            >
                              <div className="max-w-md truncate" title={entry.message}>
                                {messagePreview || <span className="italic">(không có thông báo)</span>}
                              </div>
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
            <p className="text-on-surface-variant/80">Nhật ký ứng dụng</p>
          </footer>
        </div>
      </div>

      {/* Log detail Sheet */}
      <Sheet open={!!selectedEntry} onOpenChange={(open) => !open && setSelectedEntry(null)}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>Chi tiết mục nhật ký</SheetTitle>
            <SheetDescription>
              Thông tin chi tiết và ngữ cảnh mục nhật ký
            </SheetDescription>
          </SheetHeader>
          {selectedEntry && (
            <div className="mt-6 space-y-4 px-1">
              {/* Log Info */}
              <div className="glass-card space-y-3 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Thông tin nhật ký
                </h3>
                <div className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">Mức:</span>
                    <LevelBadge level={selectedEntry.level} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">ID yêu cầu:</span>
                    {selectedEntry.request_id ? (
                      <>
                        <span className="font-mono text-xs text-on-surface flex-1 truncate">
                          {selectedEntry.request_id}
                        </span>
                        <CopyButton text={selectedEntry.request_id} />
                      </>
                    ) : (
                      <span className="text-on-surface-variant">—</span>
                    )}
                  </div>
                  <div>
                    <span className="text-on-surface-variant">Thời gian:</span>
                    <div className="mt-0.5 text-xs text-on-surface">
                      {formatLogDateTime(selectedEntry.timestamp)}
                    </div>
                  </div>
                </div>
              </div>

              {/* Message */}
              <div className="glass-card space-y-3 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Thông báo
                </h3>
                <pre
                  className="max-h-48 overflow-y-auto rounded-xl bg-surface-container-high p-3 font-mono text-xs text-on-surface"
                  style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
                >
                  {selectedEntry.message || <span className="italic text-muted-foreground">(không có thông báo)</span>}
                </pre>
              </div>

              {/* Extra Data */}
              {selectedEntry.extra && Object.keys(selectedEntry.extra).length > 0 && (
                <div className="glass-card space-y-3 rounded-2xl p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                    Dữ liệu bổ sung
                  </h3>
                  <JsonBlock data={selectedEntry.extra} />
                </div>
              )}
            </div>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}
