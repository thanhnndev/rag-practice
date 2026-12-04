"use client";

import { useCallback } from "react";
import Link from "next/link";
import {
  Users,
  Key,
  FileText,
  BarChart3,
  Search,
  Database,
  MessageSquare,
  Mail,
  Server,
  HardDrive,
  Cloud,
  Plus,
  KeyRound,
  Settings,
  ScrollText,
} from "lucide-react";
import { useMetrics } from "@/lib/hooks/useMetrics";
import { useAuditLogs } from "@/lib/hooks/useAuditLogs";
import { useDataPipeline } from "@/lib/hooks/useDataPipeline";

// ---------------------------------------------------------------------------
// Quick-link cards (full grid below table)
// ---------------------------------------------------------------------------

interface QuickLink {
  href: string;
  title: string;
  description: string;
  icon: React.ReactNode;
}

const QUICK_LINKS: QuickLink[] = [
  {
    href: "/admin/users",
    title: "Người dùng",
    description: "Quản lý người dùng, vai trò và tài khoản",
    icon: <Users className="h-5 w-5" />,
  },
  {
    href: "/admin/keys",
    title: "Khóa API",
    description: "Tạo và thu hồi khóa truy cập API",
    icon: <Key className="h-5 w-5" />,
  },
  {
    href: "/admin/audit",
    title: "Nhật ký kiểm tra",
    description: "Lịch sử yêu cầu với bộ lọc và tìm kiếm",
    icon: <FileText className="h-5 w-5" />,
  },
  {
    href: "/admin/metrics",
    title: "Số liệu",
    description: "Thống kê toàn hệ thống",
    icon: <BarChart3 className="h-5 w-5" />,
  },
  {
    href: "/admin/tracing",
    title: "Truy vết",
    description: "Dòng thời gian và hiệu suất yêu cầu",
    icon: <Search className="h-5 w-5" />,
  },
  {
    href: "/admin/pipeline",
    title: "Dữ liệu",
    description: "Kho vector Qdrant và nhập dữ liệu",
    icon: <Database className="h-5 w-5" />,
  },
];

/** Template mid-row: 3 shortcuts */
const DASHBOARD_QUICK_THREE: {
  href: string;
  label: string;
  icon: React.ReactNode;
}[] = [
  {
    href: "/admin/users",
    label: "Quản lý người dùng",
    icon: <Users className="h-5 w-5" />,
  },
  {
    href: "/admin/pipeline",
    label: "Cấu hình pipeline",
    icon: <Settings className="h-5 w-5" />,
  },
  {
    href: "/admin/logs",
    label: "Nhật ký ứng dụng",
    icon: <ScrollText className="h-5 w-5" />,
  },
];

type StatTone = "primary" | "secondary" | "tertiary" | "container";

const STAT_TONE: Record<StatTone, string> = {
  primary: "bg-primary-deep/10 text-primary-deep",
  secondary: "bg-secondary/10 text-secondary",
  tertiary: "bg-tertiary/10 text-tertiary",
  container: "bg-primary-container/20 text-primary-deep",
};

const STAT_CARD_LABELS: Record<string, string> = {
  Users: "Người dùng",
  "Active Keys": "Khóa hoạt động",
  Sessions: "Phiên hội thoại",
  Messages: "Tổng tin nhắn",
};

interface AdminStatCardProps {
  icon: React.ReactNode;
  label: string;
  value: number;
  loading: boolean;
  tone: StatTone;
}

function AdminStatCard({
  icon,
  label,
  value,
  loading,
  tone,
}: AdminStatCardProps) {
  const translated = STAT_CARD_LABELS[label] ?? label;
  const labelCaps =
    translated === "Người dùng"
      ? "Tổng số người dùng"
      : translated === "Khóa hoạt động"
        ? "API keys hoạt động"
        : translated === "Phiên hội thoại"
          ? "Phiên hội thoại"
          : translated === "Tổng tin nhắn"
            ? "Tổng tin nhắn"
            : translated;

  return (
    <div className="glass-card flex flex-col gap-4 rounded-2xl p-6">
      <div className="flex items-start justify-between">
        <div
          className={`rounded-xl p-3 ${STAT_TONE[tone]}`}
          aria-hidden
        >
          {icon}
        </div>
      </div>
      <div>
        <p className="text-label-caps uppercase tracking-wider text-on-surface-variant">
          {labelCaps}
        </p>
        {loading ? (
          <div className="mt-3 h-9 w-24 animate-pulse rounded-lg bg-surface-container-high" />
        ) : (
          <p className="text-headline-xl mt-2 font-bold text-on-surface">
            {value.toLocaleString()}
          </p>
        )}
      </div>
    </div>
  );
}

const SYSTEM_STATUS_ROWS: {
  label: string;
  status: string;
  statusClass: string;
  icon: React.ReactNode;
}[] = [
  {
    label: "GraphRAG",
    status: "Hoạt động",
    statusClass: "bg-secondary/20 text-secondary",
    icon: <Server className="h-4 w-4" />,
  },
  {
    label: "Kho vector",
    status: "Đã đồng bộ",
    statusClass: "bg-secondary/20 text-secondary",
    icon: <HardDrive className="h-4 w-4" />,
  },
  {
    label: "Máy chủ API",
    status: "Ổn định",
    statusClass: "bg-secondary/20 text-secondary",
    icon: <Cloud className="h-4 w-4" />,
  },
];

function CompactSystemStatus() {
  return (
    <div className="mt-6 rounded-xl border border-outline-variant/25 bg-surface-container-low/40 p-4">
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
        Trạng thái dịch vụ
      </h3>
      <div className="space-y-2">
        {SYSTEM_STATUS_ROWS.map((row) => (
          <div
            key={row.label}
            className="flex items-center justify-between text-sm"
          >
            <div className="flex items-center gap-2 text-on-surface">
              <span className="text-on-surface-variant">{row.icon}</span>
              {row.label}
            </div>
            <span
              className={`admin-status-pill rounded-full px-2.5 py-0.5 text-xs font-medium ${row.statusClass}`}
            >
              {row.status}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function RecentAuditRow({
  method,
  path,
  status,
  duration,
  timestamp,
}: {
  method: string;
  path: string;
  status: number;
  duration: number;
  timestamp: string;
}) {
  return (
    <tr className="transition-colors hover:bg-surface-container-lowest/30">
      <td className="p-4">
        <span
          className={`rounded px-2 py-1 font-mono text-xs font-bold ${
            method === "GET"
              ? "bg-primary-deep/10 text-primary-deep"
              : method === "POST"
                ? "bg-tertiary/10 text-tertiary"
                : "bg-surface-container-high text-on-surface-variant"
          }`}
        >
          {method}
        </span>
      </td>
      <td className="p-4 font-mono text-sm text-on-surface-variant">
        {path}
      </td>
      <td className="p-4">
        <span className={`font-semibold ${status >= 400 ? "text-error" : "text-secondary"}`}>
          {status}
        </span>
      </td>
      <td className="p-4 text-sm text-on-surface-variant">
        {duration >= 1000 ? `${(duration / 1000).toFixed(1)}s` : `${duration}ms`}
      </td>
      <td className="p-4 text-sm text-on-surface-variant">
        {new Date(timestamp).toLocaleTimeString(undefined, {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })}
      </td>
    </tr>
  );
}

export default function AdminPage() {
  const { data: metrics, loading: metricsLoading, refetch: refetchMetrics } =
    useMetrics();
  const { data: auditData, loading: auditLoading, refetch: refetchAudit } =
    useAuditLogs(0);
  const {
    data: pipelineData,
    loading: pipelineLoading,
    refetch: refetchPipeline,
  } = useDataPipeline();

  const handleRefresh = useCallback(() => {
    refetchMetrics();
    refetchAudit();
    refetchPipeline();
  }, [refetchMetrics, refetchAudit, refetchPipeline]);

  const recentLogs = auditData?.items ?? [];

  const qdrantUp = pipelineData?.qdrant_status === "up";

  return (
    <div className="flex h-full flex-col gap-6 overflow-auto p-4 md:p-8">
      <div className="mx-auto w-full max-w-7xl flex flex-col gap-6">
        {/* Header */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-headline-lg font-bold text-on-surface md:text-2xl">
              Hệ thống quản trị
            </h1>
            <p className="mt-1 text-body-md text-on-surface-variant">
              Giám sát hệ thống, người dùng và truy cập API — Luật Giáo dục AI
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled
              className="inline-flex items-center gap-1.5 rounded-xl border border-outline-variant/40 bg-primary-container px-3 py-2 text-sm font-medium text-on-primary opacity-40"
            >
              <Plus className="h-3.5 w-3.5" />
              Tạo người dùng
            </button>
            <button
              type="button"
              disabled
              className="inline-flex items-center gap-1.5 rounded-xl border border-outline-variant/40 bg-surface-container-high px-3 py-2 text-sm font-medium text-on-surface opacity-40"
            >
              <KeyRound className="h-3.5 w-3.5" />
              Tạo khóa API
            </button>
            <button
              type="button"
              onClick={handleRefresh}
              disabled={metricsLoading || auditLoading || pipelineLoading}
              className="admin-btn-secondary rounded-xl px-3 py-2 text-sm font-medium disabled:opacity-40"
            >
              Làm mới
            </button>
          </div>
        </div>

        {/* Metrics — template grid */}
        <section className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
          <AdminStatCard
            icon={<Users className="h-6 w-6" />}
            label="Users"
            value={metrics?.user_count ?? 0}
            loading={metricsLoading}
            tone="primary"
          />
          <AdminStatCard
            icon={<Key className="h-6 w-6" />}
            label="Active Keys"
            value={metrics?.active_key_count ?? 0}
            loading={metricsLoading}
            tone="secondary"
          />
          <AdminStatCard
            icon={<MessageSquare className="h-6 w-6" />}
            label="Sessions"
            value={metrics?.session_count ?? 0}
            loading={metricsLoading}
            tone="tertiary"
          />
          <AdminStatCard
            icon={<Mail className="h-6 w-6" />}
            label="Messages"
            value={metrics?.message_count ?? 0}
            loading={metricsLoading}
            tone="container"
          />
        </section>

        {/* Qdrant + Quick links — template row */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="glass-card flex flex-col items-center justify-center gap-4 rounded-2xl p-6 lg:col-span-1">
            <p className="text-body-lg text-center font-semibold text-on-surface">
              Trạng thái Qdrant
            </p>
            {pipelineLoading ? (
              <div className="h-10 w-40 animate-pulse rounded-full bg-surface-container-high" />
            ) : (
              <div
                className={`flex items-center gap-2 rounded-full px-4 py-2 ${
                  qdrantUp
                    ? "bg-secondary-container text-on-secondary-container"
                    : pipelineData?.qdrant_status === "down"
                      ? "bg-error-container text-on-error-container"
                      : "bg-surface-container-high text-on-surface-variant"
                }`}
              >
                <span
                  className={`size-3 rounded-full ${qdrantUp ? "animate-pulse bg-secondary" : "bg-outline"}`}
                />
                <span className="text-label-caps font-bold uppercase tracking-wider">
                  {pipelineData?.qdrant_status
                    ? pipelineData.qdrant_status === "up"
                      ? "Hoạt động (up)"
                      : pipelineData.qdrant_status
                    : "Chưa rõ"}
                </span>
              </div>
            )}
            {pipelineData && pipelineData.collections.length > 0 && (
              <p className="text-center text-legal-sm text-on-surface-variant">
                {pipelineData.collections.length} bộ sưu tập ·{" "}
                {pipelineData.collections
                  .reduce((sum, c) => sum + c.points_count, 0)
                  .toLocaleString()}{" "}
                điểm vector
              </p>
            )}
            <CompactSystemStatus />
          </div>

          <div className="glass-card flex flex-col gap-4 rounded-2xl p-6 lg:col-span-2">
            <h3 className="text-headline-lg font-bold text-on-surface">
              Liên kết nhanh
            </h3>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {DASHBOARD_QUICK_THREE.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex items-center gap-3 rounded-xl border border-outline-variant/30 bg-surface-container-low p-4 transition-colors hover:bg-surface-container-high"
                >
                  <span className="text-primary-deep">{item.icon}</span>
                  <span className="text-body-md font-semibold text-on-surface">
                    {item.label}
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* Recent requests — template table */}
        <section className="glass-card flex flex-col overflow-hidden rounded-2xl">
          <div className="flex flex-col gap-3 border-b border-outline-variant/30 p-6 sm:flex-row sm:items-center sm:justify-between">
            <h3 className="text-headline-lg font-bold text-on-surface">
              Yêu cầu gần đây
            </h3>
            <Link
              href="/admin/audit"
              className="text-body-md font-medium text-primary-deep hover:underline"
            >
              Xem tất cả
            </Link>
          </div>
          <div className="w-full overflow-x-auto">
            {auditLoading ? (
              <div className="space-y-2 p-6">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-10 animate-pulse rounded bg-surface-container-high"
                  />
                ))}
              </div>
            ) : recentLogs.length === 0 ? (
              <div className="p-10 text-center">
                <p className="text-body-md text-on-surface-variant">
                  Không có yêu cầu gần đây.
                </p>
                <p className="mt-1 text-legal-sm text-on-surface-variant/80">
                  Nhật ký kiểm tra sẽ hiển thị khi có lưu lượng qua hệ thống.
                </p>
              </div>
            ) : (
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="bg-surface-container-lowest/50">
                    <th className="p-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Phương thức
                    </th>
                    <th className="p-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Đường dẫn
                    </th>
                    <th className="p-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Trạng thái
                    </th>
                    <th className="p-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Thời lượng
                    </th>
                    <th className="p-4 font-semibold uppercase tracking-wide text-label-caps text-on-surface-variant">
                      Thời gian
                    </th>
                  </tr>
                </thead>
                <tbody className="text-legal-sm text-on-surface divide-y divide-outline-variant/20">
                  {recentLogs.map((entry) => (
                    <RecentAuditRow
                      key={entry.id}
                      method={entry.method}
                      path={entry.path}
                      status={entry.status_code}
                      duration={entry.duration_ms}
                      timestamp={entry.timestamp}
                    />
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>

        {/* Full quick links grid */}
        <section>
          <h3 className="mb-4 text-sm font-semibold uppercase tracking-wide text-on-surface-variant">
            Bảng quản lý
          </h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {QUICK_LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="glass-card rounded-2xl p-5 transition-all hover:border-primary-deep/30 hover:shadow-md"
              >
                <div className="flex items-center gap-4">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-surface-container-high text-primary-deep">
                    {link.icon}
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-on-surface">
                      {link.title}
                    </h4>
                    <p className="text-legal-sm text-on-surface-variant">
                      {link.description}
                    </p>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>

        <footer className="flex flex-col justify-between gap-3 border-t border-outline-variant/25 py-6 text-legal-sm text-on-surface-variant sm:flex-row sm:items-center">
          <p>
            © {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ thống
          </p>
          <div className="flex flex-wrap gap-4">
            <span className="cursor-not-allowed opacity-60">Điều khoản</span>
            <span className="cursor-not-allowed opacity-60">Bảo mật</span>
            <Link href="/admin/metrics" className="hover:text-secondary">
              Số liệu API
            </Link>
          </div>
        </footer>
      </div>
    </div>
  );
}
