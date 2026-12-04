"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { type DataPipelineCollection } from "@/lib/admin-api";
import { useDataPipeline } from "@/lib/hooks/useDataPipeline";

// ---------------------------------------------------------------------------
// Collection Card
// ---------------------------------------------------------------------------

interface CollectionCardProps {
  collection: DataPipelineCollection;
}

function CollectionCard({ collection }: CollectionCardProps) {
  const pillColor =
    collection.status === "up"
      ? "bg-secondary-container/25 text-secondary"
      : collection.status === "partial"
        ? "bg-tertiary-container/25 text-tertiary"
        : "bg-error-container/50 text-error";

  const statusLabel =
    collection.status === "up"
      ? "Hoạt động"
      : collection.status === "partial"
        ? "Một phần"
        : collection.status === "down"
          ? "Ngừng hoạt động"
          : collection.status;

  return (
    <div className="glass-card rounded-2xl p-6 transition-shadow hover:shadow-md">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-on-surface">
          {collection.name}
        </h3>
        <span
          className={`admin-status-pill ${pillColor}`}
        >
          {statusLabel}
        </span>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-4">
        <div>
          <p className="text-xs text-on-surface-variant">Điểm dữ liệu</p>
          <p className="text-lg font-bold text-on-surface">
            {collection.points_count.toLocaleString()}
          </p>
        </div>
        <div>
          <p className="text-xs text-on-surface-variant">Vector</p>
          <p className="text-lg font-bold text-on-surface">
            {collection.vectors_count.toLocaleString()}
          </p>
        </div>
        <div>
          <p className="text-xs text-on-surface-variant">Kích thước vector</p>
          <p className="text-lg font-bold text-on-surface">
            {collection.vector_size.toLocaleString()}
          </p>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Loading Skeleton
// ---------------------------------------------------------------------------

function PipelineSkeleton() {
  return (
    <div className="space-y-6">
      {/* Status badge skeleton */}
      <div className="h-6 w-24 animate-pulse rounded-full bg-surface-container-high" />
      {/* Collection cards skeleton */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <div
            key={i}
            className="glass-card rounded-2xl animate-pulse p-6"
          >
            <div className="flex items-center justify-between">
              <div className="h-4 w-32 rounded bg-surface-container" />
              <div className="h-5 w-12 rounded-full bg-surface-container" />
            </div>
            <div className="mt-4 grid grid-cols-3 gap-4">
              {Array.from({ length: 3 }).map((_, j) => (
                <div key={j} className="space-y-2">
                  <div className="h-3 w-12 rounded bg-surface-container" />
                  <div className="h-6 w-16 rounded bg-surface-container" />
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Error State
// ---------------------------------------------------------------------------

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex items-center justify-center rounded-xl border border-error bg-error-container p-12">
      <div className="text-center">
        <p className="text-sm font-medium text-error">
          Không thể tải trạng thái ống dữ liệu
        </p>
        <p className="mt-1 text-xs text-error/80">{message}</p>
        <button
          onClick={onRetry}
          className="admin-btn-primary mt-4 px-4 py-2 text-sm font-medium"
        >
          Thử lại
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Warning Panel (Qdrant down/unknown)
// ---------------------------------------------------------------------------

function WarningPanel({
  title,
  message,
}: {
  title: string;
  message: string;
}) {
  return (
    <div className="rounded-2xl border border-outline-variant bg-surface-container-high p-8">
      <div className="text-center">
        <p className="text-lg font-semibold text-on-surface">
          {title}
        </p>
        <p className="mt-1 text-sm text-on-surface-variant">
          {message}
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Empty State (no collections)
// ---------------------------------------------------------------------------

function EmptyCollections() {
  return (
    <div className="glass-card rounded-2xl p-12 text-center">
      <p className="text-sm font-medium text-on-surface-variant">
        Không tìm thấy bộ sưu tập nào
      </p>
      <p className="mt-1 text-xs text-on-surface-variant/70">
        Qdrant đã kết nối nhưng chưa có bộ sưu tập nào tồn tại.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Status Badge
// ---------------------------------------------------------------------------

function StatusBadge({ status }: { status: string }) {
  const config =
    status === "up"
      ? {
          label: "Hoạt động",
          color: "bg-tertiary-container/20 text-on-tertiary-container",
        }
      : status === "partial"
        ? {
            label: "Một phần",
            color: "bg-tertiary-fixed-dim/25 text-on-tertiary-fixed-variant",
          }
        : status === "down"
          ? {
              label: "Ngừng hoạt động",
              color: "bg-error-container/40 text-on-error-container",
            }
          : {
              label: "Không xác định",
              color:
                "bg-surface-container-high text-on-surface-variant",
            };

  return (
    <span
      className={`admin-status-pill ${config.color}`}
    >
      {config.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

export default function PipelineAdminPage() {
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);
  const { data, loading, error, refetch } = useDataPipeline();

  useEffect(() => {
    if (data) {
      setLastRefreshed(new Date());
    }
  }, [data]);

  const fetchStatus = useCallback(() => {
    refetch();
  }, [refetch]);

  return (
    <div className="admin-page-shell">
      <div className="admin-page-inner">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <h1 className="text-headline-xl font-bold text-on-surface">Ống dữ liệu</h1>
            {data && <StatusBadge status={data.qdrant_status} />}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {lastRefreshed && (
              <span className="text-legal-sm text-on-surface-variant">
                {lastRefreshed.toLocaleTimeString()}
              </span>
            )}
            {!loading && (
              <button
                type="button"
                onClick={fetchStatus}
                className="text-body-md inline-flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-low px-4 py-2.5 font-medium text-on-surface-variant transition-colors hover:bg-surface-container-high"
              >
                <RefreshCw className="size-4" aria-hidden />
                Làm mới
              </button>
            )}
          </div>
        </div>

        {loading ? (
          <PipelineSkeleton />
        ) : error ? (
          <ErrorState message={String(error)} onRetry={fetchStatus} />
        ) : data?.qdrant_status === "down" ? (
          <WarningPanel
            title="Qdrant chưa kết nối"
            message="Không thể truy cập kho vector Qdrant. Kiểm tra cấu hình Docker của bạn."
          />
        ) : data?.qdrant_status === "unknown" ? (
          <WarningPanel
            title="Qdrant chưa cấu hình"
            message="Máy chủ Qdrant chưa được thiết lập. Cấu hình QDRANT_HOST để kích hoạt ống dữ liệu."
          />
        ) : data?.collections.length === 0 ? (
          <EmptyCollections />
        ) : data?.collections ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {data.collections.map((col) => (
              <CollectionCard key={col.name} collection={col} />
            ))}
          </div>
        ) : null}

        <footer className="text-legal-sm flex flex-col justify-between gap-2 border-t border-outline-variant/25 pt-4 text-on-surface-variant sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ thống</p>
          <p className="text-on-surface-variant/80">Qdrant &amp; ống dữ liệu</p>
        </footer>
      </div>
    </div>
  );
}
