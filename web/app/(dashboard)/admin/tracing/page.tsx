"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Clock, Coins, Tag, Brain, ChevronLeft, ChevronRight, ExternalLink, ChevronDown, ChevronRight as ChevronRightIcon, Cpu, Database, GitBranch, Zap, Layers, Search } from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  AdminFilterBar,
  CopyButton,
  JsonBlock,
} from "@/components/shared";
import type { LangfuseTraceEntry, LangfuseTraceDetail, LangfuseObservation } from "@/lib/admin-api";
import { useLangfuseTraces, getLangfuseTraceDetail } from "@/lib/hooks/useLangfuseTraces";
import { getLangfuseTraceObservations } from "@/lib/admin-api";
import Link from "next/link";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatLatency(ms: number | null | undefined): string {
  if (ms == null) return "—";
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)}s`;
  return `${ms}ms`;
}

function latencyColor(ms: number | null | undefined): string {
  if (ms == null) return "text-on-surface-variant";
  if (ms < 500) return "text-secondary";
  if (ms < 2000) return "text-tertiary";
  return "text-error";
}

function formatCost(cost: number | null | undefined): string {
  if (cost == null || cost === 0) return "$0.00";
  return `$${cost.toFixed(4)}`;
}

function truncateId(id: string, len = 12): string {
  return id.length > len ? `${id.slice(0, len)}…` : id;
}

function formatTimestamp(ts: string): string {
  return new Date(ts).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function truncateText(text: string, maxLen = 200): string {
  if (!text || text.length <= maxLen) return text;
  return text.slice(0, maxLen) + "…";
}

function extractText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function SkeletonCards({ count = 6 }: { count?: number }) {
  return (
    <>
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-xl border border-l-4 border-outline-variant bg-surface-container-high p-4"
        >
          <div className="mb-2 flex items-center gap-2">
            <div className="h-5 w-32 rounded bg-surface-container" />
            <div className="h-5 w-16 rounded-full bg-surface-container" />
          </div>
          <div className="flex items-center gap-4">
            <div className="h-4 w-12 rounded bg-surface-container" />
            <div className="h-4 w-14 rounded bg-surface-container" />
            <div className="h-4 w-24 rounded bg-surface-container" />
          </div>
        </div>
      ))}
    </>
  );
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-12">
      <p className="text-sm text-on-surface-variant">
        Chưa có dấu vết Langfuse nào. Hãy gửi yêu cầu chat để tạo dấu vết.
      </p>
    </div>
  );
}

function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-12">
      <p className="text-sm text-error">{message}</p>
      <button
        onClick={onRetry}
        className="admin-btn-primary mt-3 px-4 py-1.5 text-sm font-medium"
      >
        Thử lại
      </button>
    </div>
  );
}

function ModelBadge({ model }: { model: string | null }) {
  if (!model) return null;
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-primary-container/20 px-2.5 py-0.5 text-xs font-semibold text-primary-deep">
      <Brain className="h-3 w-3" />
      {model}
    </span>
  );
}

function TagBadges({ tags }: { tags: string[] }) {
  if (!tags || tags.length === 0) return null;
  return (
    <span className="inline-flex items-center gap-1">
      <Tag className="h-3 w-3 text-on-surface-variant" />
      {tags.slice(0, 3).map((tag) => (
        <span
          key={tag}
          className="rounded-full bg-surface-container px-2 py-0.5 text-[10px] text-on-surface-variant"
        >
          {tag}
        </span>
      ))}
      {tags.length > 3 && (
        <span className="text-[10px] text-on-surface-variant">
          +{tags.length - 3}
        </span>
      )}
    </span>
  );
}

function TraceCard({
  entry,
  onClick,
}: {
  entry: LangfuseTraceEntry;
  onClick?: () => void;
}) {
  return (
    <div
      className="glass-card cursor-pointer rounded-2xl border border-l-4 border-outline-variant border-l-primary-deep bg-surface p-4 transition-shadow hover:shadow-md"
      onClick={onClick}
    >
      {/* Primary row: name + model */}
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-on-surface">
          {entry.name || <span className="text-on-surface-variant">Unnamed trace</span>}
        </span>
        <ModelBadge model={entry.model} />
      </div>

      {/* Secondary row: latency + cost */}
      <div className="mb-2 flex items-center gap-4 text-xs">
        <span className={`inline-flex items-center gap-1 font-mono font-semibold ${latencyColor(entry.latency_ms)}`}>
          <Clock className="h-3 w-3" />
          {formatLatency(entry.latency_ms)}
        </span>
        <span className="inline-flex items-center gap-1 font-mono text-on-surface-variant">
          <Coins className="h-3 w-3" />
          {formatCost(entry.total_cost)}
        </span>
      </div>

      {/* Tertiary row: timestamp + id + userId + tags */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-on-surface-variant">
        <span>{formatTimestamp(entry.timestamp)}</span>
        <span
          className="font-mono"
          title={entry.id}
        >
          {truncateId(entry.id)}
        </span>
        {entry.user_id && (
          <span className="font-mono" title={entry.user_id}>
            {truncateId(entry.user_id, 8)}
          </span>
        )}
        <TagBadges tags={entry.tags} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Span Tree Component
// ---------------------------------------------------------------------------

function SpanTreeNode({
  observation,
  allObservations,
  depth = 0,
}: {
  observation: LangfuseObservation;
  allObservations: LangfuseObservation[];
  depth?: number;
}) {
  const [expanded, setExpanded] = useState(true);
  const children = allObservations.filter(
    (o) => o.parent_observation_id === observation.id
  );

  const typeIcon = (type: string | null) => {
    switch (type) {
      case "generation":
        return <Brain className="h-3.5 w-3.5 text-violet-500" />;
      case "tool":
        return <Cpu className="h-3.5 w-3.5 text-amber-500" />;
      case "retriever":
        return <Database className="h-3.5 w-3.5 text-emerald-500" />;
      case "span":
        return <Layers className="h-3.5 w-3.5 text-blue-500" />;
      case "chain":
        return <GitBranch className="h-3.5 w-3.5 text-cyan-500" />;
      default:
        return <Zap className="h-3.5 w-3.5 text-on-surface-variant" />;
    }
  };

  const typeColor = (type: string | null) => {
    switch (type) {
      case "generation":
        return "border-l-violet-500";
      case "tool":
        return "border-l-amber-500";
      case "retriever":
        return "border-l-emerald-500";
      case "span":
        return "border-l-blue-500";
      case "chain":
        return "border-l-cyan-500";
      default:
        return "border-l-outline-variant";
    }
  };

  return (
    <div>
      <div
        className={`flex items-center gap-2 rounded-lg border-l-4 ${typeColor(observation.type)} bg-surface-container-high px-3 py-2 text-xs cursor-pointer hover:bg-surface-container`}
        style={{ paddingLeft: `${depth * 16 + 12}px` }}
        onClick={() => children.length > 0 && setExpanded(!expanded)}
      >
        {children.length > 0 ? (
          expanded ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-on-surface-variant" />
          ) : (
            <ChevronRightIcon className="h-3 w-3 shrink-0 text-on-surface-variant" />
          )
        ) : (
          <span className="w-3" />
        )}
        {typeIcon(observation.type)}
        <span className="flex-1 font-medium text-on-surface truncate">
          {observation.name || observation.type || "unnamed"}
        </span>
        {observation.latency_ms != null && (
          <span className="font-mono text-on-surface-variant shrink-0">
            {observation.latency_ms >= 1000
              ? `${(observation.latency_ms / 1000).toFixed(2)}s`
              : `${observation.latency_ms}ms`}
          </span>
        )}
      </div>
      {expanded &&
        children.map((child) => (
          <SpanTreeNode
            key={child.id}
            observation={child}
            allObservations={allObservations}
            depth={depth + 1}
          />
        ))}
    </div>
  );
}

function SpanTree({
  traceId,
}: {
  traceId: string;
}) {
  const [observations, setObservations] = useState<LangfuseObservation[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getLangfuseTraceObservations(traceId)
      .then((res) => {
        if (!cancelled) {
          setObservations(res.observations || []);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [traceId]);

  if (loading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="h-8 animate-pulse rounded-lg bg-surface-container"
          />
        ))}
      </div>
    );
  }

  if (observations.length === 0) {
    return (
      <p className="text-sm text-on-surface-variant">
        Chưa có span con nào. Dấu vết này có thể chỉ có một span gốc.
      </p>
    );
  }

  // Find root observations (no parent)
  const roots = observations.filter((o) => !o.parent_observation_id);

  return (
    <div className="space-y-1">
      {roots.map((root) => (
        <SpanTreeNode
          key={root.id}
          observation={root}
          allObservations={observations}
        />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Detail Sheet
// ---------------------------------------------------------------------------

function TraceDetailSheet({
  traceId,
  open,
  onOpenChange,
}: {
  traceId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [detail, setDetail] = useState<LangfuseTraceDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    if (!traceId || !open) return;

    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);

    getLangfuseTraceDetail(traceId)
      .then((d) => {
        if (!cancelled) {
          setDetail(d);
          setDetailLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDetailError(String(err));
          setDetailLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [traceId, open]);

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>Chi tiết dấu vết Langfuse</SheetTitle>
          <SheetDescription>
            Thông tin chi tiết về dấu vết
          </SheetDescription>
        </SheetHeader>

        {detailLoading && (
          <div className="mt-6 px-1">
            <div className="animate-pulse space-y-4">
              <div className="h-8 rounded bg-surface-container" />
              <div className="h-24 rounded bg-surface-container" />
              <div className="h-32 rounded bg-surface-container" />
            </div>
          </div>
        )}

        {detailError && (
          <div className="mt-6 px-1">
            <p className="text-sm text-error">
              Không thể tải chi tiết: {detailError}
            </p>
          </div>
        )}

        {detail && !detailLoading && (
          <div className="mt-6 space-y-4 overflow-auto px-1" style={{ maxHeight: "calc(100vh - 180px)" }}>
            {/* Trace Info */}
            <div className="glass-card space-y-3 rounded-2xl p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                Thông tin dấu vết
              </h3>
              <div className="space-y-2 text-sm">
                <div className="flex items-center gap-2">
                  <span className="text-on-surface-variant">Tên:</span>
                  <span className="text-xs text-on-surface flex-1">
                    {detail.name || "—"}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-on-surface-variant">ID:</span>
                  <span className="font-mono text-xs text-on-surface flex-1 truncate">
                    {detail.id}
                  </span>
                  <CopyButton text={detail.id} />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-on-surface-variant">Model:</span>
                  <ModelBadge model={detail.model} />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-on-surface-variant">Người dùng:</span>
                  {detail.user_id ? (
                    <>
                      <span className="font-mono text-xs text-on-surface flex-1 truncate">
                        {detail.user_id}
                      </span>
                      <CopyButton text={detail.user_id} />
                    </>
                  ) : (
                    <span className="text-on-surface-variant">—</span>
                  )}
                </div>
                {detail.tags && detail.tags.length > 0 && (
                  <div className="flex items-start gap-2">
                    <span className="text-on-surface-variant">Tags:</span>
                    <div className="flex flex-wrap gap-1">
                      {detail.tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded-full bg-surface-container px-2 py-0.5 text-xs text-on-surface-variant"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Performance */}
            <div className="glass-card space-y-3 rounded-2xl p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                Hiệu suất
              </h3>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <span className="text-xs text-on-surface-variant">Độ trễ</span>
                  <div className={`font-mono text-sm font-semibold ${latencyColor(detail.latency_ms)}`}>
                    {formatLatency(detail.latency_ms)}
                  </div>
                </div>
                <div>
                  <span className="text-xs text-on-surface-variant">Chi phí</span>
                  <div className="font-mono text-sm text-on-surface">
                    {formatCost(detail.total_cost)}
                  </div>
                </div>
              </div>
            </div>

            {/* Input / Output */}
            {detail.input && (
              <div className="glass-card space-y-2 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Input
                </h3>
                <div className="max-h-48 overflow-auto rounded-lg bg-surface-container-high p-3 text-xs font-mono text-on-surface">
                  {truncateText(extractText(detail.input))}
                </div>
              </div>
            )}

            {detail.output && (
              <div className="glass-card space-y-2 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Output
                </h3>
                <div className="max-h-48 overflow-auto rounded-lg bg-surface-container-high p-3 text-xs font-mono text-on-surface">
                  {truncateText(extractText(detail.output))}
                </div>
              </div>
            )}

            {/* Metadata */}
            {detail.metadata && Object.keys(detail.metadata).length > 0 && (
              <div className="glass-card space-y-2 rounded-2xl p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                  Metadata
                </h3>
                <JsonBlock data={detail.metadata} />
              </div>
            )}

            {/* Span Tree */}
            <div className="glass-card space-y-2 rounded-2xl p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant flex items-center gap-1.5">
                <Search className="h-3.5 w-3.5" />
                Cấu trúc spans
              </h3>
              <SpanTree traceId={detail.id} />
            </div>

            {/* Timestamp */}
            <div className="glass-card space-y-2 rounded-2xl p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
                Thời gian
              </h3>
              <div className="text-xs text-on-surface">
                {formatTimestamp(detail.timestamp)}
              </div>
            </div>

            {/* Langfuse URL */}
            {detail.url && (
              <div className="glass-card rounded-2xl p-4">
                <Link
                  href={detail.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="admin-btn-secondary inline-flex items-center gap-1.5 text-sm"
                >
                  Mở trên Langfuse
                  <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0 0L10 14" />
                  </svg>
                </Link>
              </div>
            )}
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

const DEFAULT_LIMIT = 50;

export default function TracingPage() {
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const { data, loading, error, refetch } = useLangfuseTraces(offset);

  const entries = data?.entries ?? [];
  const total = data?.total ?? 0;

  const handleRefresh = useCallback(() => {
    setOffset(0);
    refetch();
  }, [refetch]);

  const handleClearFilters = () => {
    setSearch("");
  };

  const filteredEntries = entries.filter((entry) => {
    if (!search) return true;
    const lower = search.toLowerCase();
    return (
      (entry.name && entry.name.toLowerCase().includes(lower)) ||
      entry.id.toLowerCase().includes(lower)
    );
  });

  const handleRowClick = (entry: LangfuseTraceEntry) => {
    setSelectedTraceId(entry.id);
    setSheetOpen(true);
  };

  const currentPage = Math.floor(offset / DEFAULT_LIMIT) + 1;
  const totalPages = Math.ceil(total / DEFAULT_LIMIT) || 1;

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">Dấu vết Langfuse</h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                <span className="font-semibold text-on-surface">{total}</span> dấu vết
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Link
                href={`${process.env.NEXT_PUBLIC_LANGFUSE_HOST ?? "http://localhost:27491"}/trproject/proj-luat-giao-duc/tracesaces`}
                target="_blank"
                rel="noopener noreferrer"
                className="admin-btn-secondary inline-flex items-center gap-1.5 text-sm"
              >
                Mở Langfuse
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={loading}
                className="text-body-md inline-flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-low px-4 py-2.5 font-medium text-on-surface-variant transition-colors hover:bg-surface-container-high disabled:opacity-40"
              >
                <RefreshCw className={`size-4 ${loading ? "animate-spin" : ""}`} aria-hidden />
                {loading ? "Đang tải…" : "Làm mới"}
              </button>
            </div>
          </div>

          <AdminFilterBar
            search={search}
            onSearchChange={setSearch}
            searchPlaceholder="Tìm theo tên hoặc ID dấu vết..."
            onClear={handleClearFilters}
          />

          <div className="glass-card flex min-h-[240px] flex-col overflow-hidden rounded-2xl">
            <div className="space-y-3 overflow-auto p-4">
              {loading ? (
                <SkeletonCards />
              ) : error ? (
                <ErrorState message={String(error)} onRetry={handleRefresh} />
              ) : filteredEntries.length === 0 ? (
                <EmptyState />
              ) : (
                filteredEntries.map((entry) => (
                  <TraceCard
                    key={entry.id}
                    entry={entry}
                    onClick={() => handleRowClick(entry)}
                  />
                ))
              )}
            </div>

            {!loading && !error && filteredEntries.length > 0 && (
              <div className="mt-auto flex flex-col gap-3 border-t border-outline-variant/30 bg-surface-container-lowest/30 p-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-legal-sm text-on-surface-variant">
                  Trang{" "}
                  <span className="font-semibold text-on-surface">{currentPage}</span> /{" "}
                  <span className="font-semibold text-on-surface">{totalPages}</span>
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setOffset((o) => Math.max(0, o - DEFAULT_LIMIT))}
                    disabled={offset === 0}
                    className="rounded-lg border border-outline-variant p-2 text-on-surface-variant transition-colors hover:bg-surface-container-low disabled:opacity-50"
                    aria-label="Trang trước"
                  >
                    <ChevronLeft className="size-4" aria-hidden />
                  </button>
                  <button
                    type="button"
                    onClick={() => setOffset((o) => o + DEFAULT_LIMIT)}
                    disabled={offset + DEFAULT_LIMIT >= total}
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
            <p className="text-on-surface-variant/80">Langfuse tracing</p>
          </footer>
        </div>
      </div>

      <TraceDetailSheet
        traceId={selectedTraceId}
        open={sheetOpen}
        onOpenChange={setSheetOpen}
      />
    </>
  );
}
