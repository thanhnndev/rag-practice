"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  CopyButton,
  JsonBlock,
} from "@/components/shared";
import type { AuditLogEntry, AuditLogFilters } from "@/lib/admin-api";
import { useAuditLogs } from "@/lib/hooks/useAuditLogs";
import { AdminFilterBar, EmptyState, ErrorState, SkeletonRows } from "@/components/shared";
import { formatDuration, methodColor, statusColor } from "@/lib/ui-utils";

// ---------------------------------------------------------------------------
// Page-specific badges (use imported utilities)
// ---------------------------------------------------------------------------

function durationColor(ms: number): string {
  if (ms < 200) return "text-secondary";
  if (ms < 1000) return "text-tertiary";
  return "text-error";
}

function MethodBadge({ method }: { method: string }) {
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${methodColor(method)}`}
    >
      {method}
    </span>
  );
}

function StatusBadge({ code }: { code: number }) {
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusColor(code)}`}
    >
      {code}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

const DEFAULT_LIMIT = 50;

export default function AuditLogsPage() {
  const [entries, setEntries] = useState<AuditLogEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [filters, setFilters] = useState<AuditLogFilters>({});
  const [selectedEntry, setSelectedEntry] = useState<AuditLogEntry | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const { data, loading, error, refetch } = useAuditLogs(skip, filters);

  useEffect(() => {
    if (data) {
      setEntries(data.items);
      setTotal(data.total);
    }
  }, [data]);

  useEffect(() => {
    setSkip(0);
  }, [filters]);

  const handleApplyFilters = (newFilters: AuditLogFilters) => {
    setFilters(newFilters);
  };

  const handleClearFilters = () => {
    setFilters({});
  };

  const handleRowClick = (entry: AuditLogEntry) => {
    setSelectedEntry(entry);
    setSheetOpen(true);
  };

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">
                Nhật ký kiểm toán
              </h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                <span className="font-semibold text-on-surface">{total}</span>{" "}
                bản ghi
              </p>
            </div>
          </div>

          <AdminFilterBar
            search=""
            onSearchChange={() => {}}
            searchPlaceholder="Tìm kiếm nhật ký..."
            onClear={handleClearFilters}
          >
            <div>
              <label className="mb-1 block text-xs font-medium text-on-surface-variant">
                Phương thức
              </label>
            <select
              value={filters.method || ""}
              onChange={(e) =>
                handleApplyFilters({
                  ...filters,
                  method: e.target.value || undefined,
                })
              }
              className="admin-input"
            >
              <option value="">Tất cả</option>
              <option value="GET">GET</option>
              <option value="POST">POST</option>
              <option value="PUT">PUT</option>
              <option value="DELETE">DELETE</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-on-surface-variant">
              Mã trạng thái
            </label>
            <input
              type="number"
              value={filters.status_code ?? ""}
              placeholder="vd. 200"
              onChange={(e) => {
                const val = e.target.value;
                handleApplyFilters({
                  ...filters,
                  status_code: val ? Number(val) : undefined,
                });
              }}
              className="admin-input w-24"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-on-surface-variant">
              Đường dẫn
            </label>
            <input
              type="text"
              value={filters.path || ""}
              placeholder="/api/..."
              onChange={(e) =>
                handleApplyFilters({ ...filters, path: e.target.value || undefined })
              }
              className="admin-input w-40"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-on-surface-variant">
              ID người dùng
            </label>
            <input
              type="text"
              value={filters.user_id || ""}
              placeholder="UUID..."
              onChange={(e) =>
                handleApplyFilters({ ...filters, user_id: e.target.value || undefined })
              }
              className="admin-input w-40"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-on-surface-variant">
              Từ
            </label>
            <input
              type="date"
              value={filters.date_from || ""}
              onChange={(e) =>
                handleApplyFilters({ ...filters, date_from: e.target.value || undefined })
              }
              className="admin-input"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-on-surface-variant">
              Đến
            </label>
            <input
              type="date"
              value={filters.date_to || ""}
              onChange={(e) =>
                handleApplyFilters({ ...filters, date_to: e.target.value || undefined })
              }
              className="admin-input"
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
                      Phương thức
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Đường dẫn
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Trạng thái
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Thời lượng
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      IP
                    </th>
                    <th className="px-6 py-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      ID người dùng
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-outline-variant/30">
                  {loading ? (
                    <SkeletonRows count={8} colSpan={7} />
                  ) : error ? (
                    <ErrorState message={String(error)} onRetry={refetch} colSpan={7} />
                  ) : entries.length === 0 ? (
                    <EmptyState colSpan={7} />
                  ) : (
                    entries.map((entry) => (
                      <tr
                        key={entry.id}
                        className="cursor-pointer transition-colors hover:bg-surface-container-low/50"
                        onClick={() => handleRowClick(entry)}
                      >
                        <td className="whitespace-nowrap px-6 py-4 text-on-surface-variant">
                          {new Date(entry.timestamp).toLocaleDateString(undefined, {
                            year: "numeric",
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                          })}
                        </td>
                        <td className="px-6 py-4">
                          <MethodBadge method={entry.method} />
                        </td>
                        <td className="font-mono px-6 py-4 text-xs text-on-surface-variant">
                          {entry.path}
                        </td>
                        <td className="px-6 py-4">
                          <StatusBadge code={entry.status_code} />
                        </td>
                        <td className="px-6 py-4 text-on-surface-variant">
                          {formatDuration(entry.duration_ms)}
                        </td>
                        <td className="font-mono px-6 py-4 text-xs text-on-surface-variant">
                          {entry.ip}
                        </td>
                        <td className="font-mono px-6 py-4 text-xs text-on-surface-variant">
                          {entry.user_id ?? "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {!loading && !error && entries.length > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Hiển thị{" "}
                  <span className="font-semibold text-on-surface">{skip + 1}</span>
                  –
                  <span className="font-semibold text-on-surface">
                    {Math.min(skip + entries.length, total)}
                  </span>{" "}
                  trong tổng số{" "}
                  <span className="font-semibold text-on-surface">{total}</span>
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
            <p className="text-on-surface-variant/80">Nhật ký kiểm toán API</p>
          </footer>
        </div>
      </div>
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>Chi tiết nhật ký kiểm toán</SheetTitle>
            <SheetDescription>
              Thông tin mục nhật ký kiểm toán
            </SheetDescription>
          </SheetHeader>
          {selectedEntry && (
            <div className="mt-6 space-y-4 px-1">
              {/* Request Info */}
              <div className="glass-card space-y-3 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Thông tin yêu cầu
                </h3>
                <div className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">Phương thức:</span>
                    <MethodBadge method={selectedEntry.method} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">Đường dẫn:</span>
                    <span className="font-mono text-xs text-on-surface flex-1 truncate">
                      {selectedEntry.path}
                    </span>
                    <CopyButton text={selectedEntry.path} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">Trạng thái:</span>
                    <StatusBadge code={selectedEntry.status_code} />
                  </div>
                </div>
              </div>

              {/* Timing */}
              <div className="glass-card space-y-3 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Thời gian
                </h3>
                <div className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">Thời lượng:</span>
                    <span className={`font-mono text-xs font-semibold ${durationColor(selectedEntry.duration_ms)}`}>
                      {formatDuration(selectedEntry.duration_ms)}
                    </span>
                  </div>
                  <div>
                    <span className="text-on-surface-variant">Thời gian:</span>
                    <div className="mt-0.5 text-xs text-on-surface">
                      {new Date(selectedEntry.timestamp).toLocaleDateString(undefined, {
                        year: "numeric",
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </div>
                  </div>
                </div>
              </div>

              {/* Context */}
              <div className="glass-card space-y-3 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Ngữ cảnh
                </h3>
                <div className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">ID yêu cầu:</span>
                    <span className="font-mono text-xs text-on-surface flex-1 truncate">
                      {selectedEntry.request_id}
                    </span>
                    <CopyButton text={selectedEntry.request_id} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">ID người dùng:</span>
                    {selectedEntry.user_id ? (
                      <>
                        <span className="font-mono text-xs text-on-surface flex-1 truncate">
                          {selectedEntry.user_id}
                        </span>
                        <CopyButton text={selectedEntry.user_id} />
                      </>
                    ) : (
                      <span className="text-on-surface-variant">—</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-on-surface-variant">IP:</span>
                    <span className="font-mono text-xs text-on-surface">
                      {selectedEntry.ip}
                    </span>
                    <CopyButton text={selectedEntry.ip} />
                  </div>
                  {/* Headers: show only if present on the entry */}
                  {(() => {
                    const headers = (selectedEntry as unknown as Record<string, unknown>).headers;
                    return headers ? (
                      <div>
                        <span className="text-on-surface-variant">Tiêu đề:</span>
                        <div className="mt-1">
                          <JsonBlock data={headers as Record<string, unknown>} maxHeight="16rem" />
                        </div>
                      </div>
                    ) : null;
                  })()}
                </div>
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}
