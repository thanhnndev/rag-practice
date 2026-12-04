"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Users,
  Key,
  MessageSquare,
  Mail,
  ThumbsUp,
  ThumbsDown,
  RefreshCw,
  ExternalLink,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { type AdminMetricsResponse } from "@/lib/admin-api";
import { useMetrics } from "@/lib/hooks/useMetrics";
import { useFeedbackStats } from "@/lib/hooks/useFeedbackStats";
import { useEnhancedMetrics } from "@/lib/hooks/useEnhancedMetrics";
import { useLangfuseMetrics } from "@/lib/hooks/useLangfuseMetrics";
import Link from "next/link";

// ---------------------------------------------------------------------------
// Metric Card
// ---------------------------------------------------------------------------

interface MetricCardProps {
  icon: React.ReactNode;
  label: string;
  value: number;
}

function MetricCard({ icon, label, value }: MetricCardProps) {
  return (
    <div className="glass-card rounded-2xl p-6 transition-shadow hover:shadow-md">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-surface-container-high text-primary-deep">
          <span className="text-lg">{icon}</span>
        </div>
        <div>
          <p className="text-sm font-medium text-on-surface-variant">
            {label}
          </p>
          <p className="text-3xl font-bold text-on-surface">
            {value.toLocaleString()}
          </p>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Loading Skeleton
// ---------------------------------------------------------------------------

function MetricsSkeleton() {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-xl border border-outline-variant bg-surface-container p-6"
        >
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-outline-variant" />
            <div className="flex-1 space-y-2">
              <div className="h-3 w-16 rounded bg-outline-variant" />
              <div className="h-8 w-24 rounded bg-outline-variant" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Error State
// ---------------------------------------------------------------------------

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="glass-card rounded-2xl p-12">
      <div className="text-center">
        <p className="text-sm font-medium text-error">
          Không thể tải số liệu
        </p>
        <p className="mt-1 text-xs text-error">
          {message}
        </p>
        <button
          onClick={onRetry}
          className="mt-4 rounded-xl bg-error px-4 py-2 text-sm font-medium text-on-error transition-opacity hover:opacity-90"
        >
          Thử lại
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Feedback Stats Card
// ---------------------------------------------------------------------------

function FeedbackStatsCard({
  thumbsUp,
  thumbsDown,
  total,
}: {
  thumbsUp: number;
  thumbsDown: number;
  total: number;
}) {
  const pctUp = total > 0 ? Math.round((thumbsUp / total) * 100) : 0;
  const pctDown = total > 0 ? Math.round((thumbsDown / total) * 100) : 0;
  return (
    <div className="glass-card rounded-2xl p-6">
      <p className="text-sm font-medium text-on-surface-variant">
        Phản hồi
      </p>
      <div className="mt-3 flex gap-6">
        <div className="flex items-center gap-2">
          <ThumbsUp className="h-5 w-5 text-primary-deep" />
          <p className="text-3xl font-bold text-primary-deep">
            {thumbsUp}
          </p>
          <p className="text-xs text-on-surface-variant">
            Tích cực ({pctUp}%)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <ThumbsDown className="h-5 w-5 text-error" />
          <p className="text-3xl font-bold text-error">
            {thumbsDown}
          </p>
          <p className="text-xs text-on-surface-variant">
            Tiêu cực ({pctDown}%)
          </p>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Token Trend Chart
// ---------------------------------------------------------------------------

interface TokenTrendChartProps {
  data: Array<{ date: string; tokens: number }>;
}

function TokenTrendChart({ data }: TokenTrendChartProps) {
  return (
    <div className="glass-card rounded-2xl p-6">
      <p className="mb-4 text-sm font-medium text-on-surface-variant">
        Xu hướng sử dụng Token
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-outline-variant)"
            opacity={0.4}
          />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-outline-variant)" }}
          />
          <YAxis
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={50}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-container)",
              border: "1px solid var(--color-outline-variant)",
              borderRadius: "8px",
              fontSize: 12,
              color: "var(--color-on-surface)",
            }}
            labelStyle={{
              color: "var(--color-on-surface-variant)",
              marginBottom: 4,
            }}
          />
          <Line
            type="monotone"
            dataKey="tokens"
            stroke="var(--color-primary)"
            strokeWidth={2}
            dot={false}
            name="Token"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Session Trend Chart
// ---------------------------------------------------------------------------

interface SessionTrendChartProps {
  data: Array<{ date: string; sessions: number }>;
}

function SessionTrendChart({ data }: SessionTrendChartProps) {
  return (
    <div className="glass-card rounded-2xl p-6">
      <p className="mb-4 text-sm font-medium text-on-surface-variant">
        Xu hướng hoạt động Phiên chat
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-outline-variant)"
            opacity={0.4}
          />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-outline-variant)" }}
          />
          <YAxis
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={40}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-container)",
              border: "1px solid var(--color-outline-variant)",
              borderRadius: "8px",
              fontSize: 12,
              color: "var(--color-on-surface)",
            }}
            labelStyle={{
              color: "var(--color-on-surface-variant)",
              marginBottom: 4,
            }}
          />
          <Line
            type="monotone"
            dataKey="sessions"
            stroke="var(--color-secondary, var(--color-primary))"
            strokeWidth={2}
            dot={false}
            name="Phiên chat"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Response Time Chart
// ---------------------------------------------------------------------------

interface ResponseTimeChartProps {
  p50: number | null;
  p95: number | null;
  p99: number | null;
}

function ResponseTimeChart({ p50, p95, p99 }: ResponseTimeChartProps) {
  const chartData = [
    { label: "p50", value: p50 ?? 0, display: p50 !== null ? `${p50}ms` : "—" },
    { label: "p95", value: p95 ?? 0, display: p95 !== null ? `${p95}ms` : "—" },
    { label: "p99", value: p99 ?? 0, display: p99 !== null ? `${p99}ms` : "—" },
  ];

  return (
    <div className="glass-card rounded-2xl p-6">
      <p className="mb-4 text-sm font-medium text-on-surface-variant">
        Phân bố thời gian phản hồi
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart
          data={chartData}
          margin={{ top: 4, right: 8, bottom: 4, left: 0 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-outline-variant)"
            opacity={0.4}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-outline-variant)" }}
          />
          <YAxis
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={50}
            tickFormatter={(v) => (v === 0 ? "—" : `${v}ms`)}
          />
          <Tooltip
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            formatter={(value: any, name: any, props: any) => [
              props.payload?.display ?? String(value),
              "Thời gian phản hồi",
            ]}
            contentStyle={{
              backgroundColor: "var(--color-surface-container)",
              border: "1px solid var(--color-outline-variant)",
              borderRadius: "8px",
              fontSize: 12,
              color: "var(--color-on-surface)",
            }}
            labelStyle={{
              color: "var(--color-on-surface-variant)",
              marginBottom: 4,
            }}
          />
          <Bar
            dataKey="value"
            fill="var(--color-primary)"
            radius={[4, 4, 0, 0]}
            name="Thời gian phản hồi"
            label={{
              position: "top",
              // eslint-disable-next-line @typescript-eslint/no-explicit-any
              formatter: (v: any) => (v === 0 ? "—" : `${v}ms`),
              fill: "var(--color-on-surface-variant)",
              fontSize: 11,
            }}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Error Rate by Endpoint Chart
// ---------------------------------------------------------------------------

interface ErrorRateChartProps {
  data: Array<{ path: string; total: number; errors: number; error_rate: number }>;
}

function ErrorRateChart({ data }: ErrorRateChartProps) {
  const chartData = data.slice(0, 8).map((e) => ({
    ...e,
    path: e.path.length > 25 ? e.path.slice(0, 22) + "…" : e.path,
  }));

  return (
    <div className="glass-card rounded-2xl p-6">
      <p className="mb-4 text-sm font-medium text-on-surface-variant">
        Tỷ lệ lỗi theo Endpoint
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart
          data={chartData}
          margin={{ top: 4, right: 8, bottom: 4, left: 0 }}
          layout="vertical"
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-outline-variant)"
            opacity={0.4}
            horizontal={false}
          />
          <XAxis
            type="number"
            domain={[0, 100]}
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-outline-variant)" }}
            tickFormatter={(v) => `${v}%`}
          />
          <YAxis
            type="category"
            dataKey="path"
            tick={{ fill: "var(--color-on-surface-variant)", fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            width={120}
          />
          <Tooltip
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            formatter={(value: any) => [`${Number(value).toFixed(1)}%`, "Tỷ lệ lỗi"]}
            contentStyle={{
              backgroundColor: "var(--color-surface-container)",
              border: "1px solid var(--color-outline-variant)",
              borderRadius: "8px",
              fontSize: 12,
              color: "var(--color-on-surface)",
            }}
            labelStyle={{
              color: "var(--color-on-surface-variant)",
              marginBottom: 4,
            }}
          />
          <Bar
            dataKey="error_rate"
            fill="var(--color-error)"
            radius={[0, 4, 4, 0]}
            name="Tỷ lệ lỗi"
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Enhanced Metrics Charts Section
// ---------------------------------------------------------------------------

function EnhancedChartsSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {Array.from({ length: 4 }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-xl border border-outline-variant bg-surface-container p-6"
        >
          <div className="mb-4 h-4 w-40 rounded bg-outline-variant" />
          <div className="h-[200px] rounded bg-outline-variant" />
        </div>
      ))}
    </div>
  );
}

function EnhancedChartsSection() {
  const { data, loading } = useEnhancedMetrics();

  if (loading) {
    return <EnhancedChartsSkeleton />;
  }

  if (!data) {
    return null;
  }

  const hasTrendData =
    data.token_trend.length > 0 || data.session_trend.length > 0;
  const hasPercentileData =
    data.response_times.p50 !== null ||
    data.response_times.p95 !== null ||
    data.response_times.p99 !== null;
  const hasErrorData = data.error_rates.length > 0;

  if (!hasTrendData && !hasPercentileData && !hasErrorData) {
    return null;
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-base font-semibold text-on-surface">
        Phân tích hiệu suất
      </h2>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {data.token_trend.length > 0 && (
          <TokenTrendChart data={data.token_trend} />
        )}
        {data.session_trend.length > 0 && (
          <SessionTrendChart data={data.session_trend} />
        )}
        {hasPercentileData && (
          <ResponseTimeChart
            p50={data.response_times.p50}
            p95={data.response_times.p95}
            p99={data.response_times.p99}
          />
        )}
        {data.error_rates.length > 0 && (
          <ErrorRateChart data={data.error_rates} />
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Langfuse Metrics Section
// ---------------------------------------------------------------------------

function LangfuseMetricsSkeleton() {
  return (
    <div className="animate-pulse rounded-xl border border-outline-variant bg-surface-container p-6">
      <div className="mb-4 h-4 w-32 rounded bg-outline-variant" />
      <div className="grid grid-cols-3 gap-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-16 rounded bg-outline-variant" />
        ))}
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="h-[200px] rounded bg-outline-variant" />
        <div className="h-[200px] rounded bg-outline-variant" />
      </div>
    </div>
  );
}

function LangfuseMetricsSection() {
  const [window, setWindow] = useState<"7d" | "30d">("7d");
  const { data, loading, error, refetch } = useLangfuseMetrics(window);

  if (loading) {
    return <LangfuseMetricsSkeleton />;
  }

  if (error || !data) {
    return null;
  }

  // Hide section if all values are zero/empty
  const hasAnyData =
    data.total_traces > 0 ||
    (data.total_cost !== null && data.total_cost > 0) ||
    data.total_tokens > 0 ||
    data.daily.length > 0 ||
    data.by_model.length > 0;

  if (!hasAnyData) {
    return null;
  }

  const formatCost = (cost: number | null | undefined): string => {
    if (cost === null || cost === undefined) return "N/A";
    return `$${cost.toFixed(2)}`;
  };

  // Cost trend chart data
  const costTrendData = data.daily
    .filter((d) => d.total_cost !== null && d.total_cost !== undefined)
    .map((d) => ({
      date: d.date,
      total_cost: d.total_cost,
    }));

  // Token usage by model chart data
  const modelTokenData = data.by_model.map((m) => ({
    model: m.model,
    total_input_tokens: m.total_input_tokens,
    total_output_tokens: m.total_output_tokens,
  }));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-on-surface">
          Dữ liệu Langfuse
        </h2>
        <div className="flex rounded-xl border border-outline-variant overflow-hidden">
          {(["7d", "30d"] as const).map((w) => (
            <button
              key={w}
              onClick={() => setWindow(w)}
              className={`px-3 py-1.5 text-sm font-medium transition-colors ${
                window === w
                  ? "bg-primary-container text-on-primary-container"
                  : "bg-transparent text-on-surface-variant hover:bg-surface-container-low"
              }`}
            >
              {w}
            </button>
          ))}
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-3 gap-4">
        <div className="glass-card rounded-2xl p-5">
          <p className="text-xs font-medium text-on-surface-variant">
            Total traces
          </p>
          <p className="mt-1 text-2xl font-bold text-on-surface">
            {data.total_traces.toLocaleString()}
          </p>
        </div>
        <div className="glass-card rounded-2xl p-5">
          <p className="text-xs font-medium text-on-surface-variant">
            Total cost
          </p>
          <p className="mt-1 text-2xl font-bold text-on-surface">
            {formatCost(data.total_cost)}
          </p>
        </div>
        <div className="glass-card rounded-2xl p-5">
          <p className="text-xs font-medium text-on-surface-variant">
            Total tokens
          </p>
          <p className="mt-1 text-2xl font-bold text-on-surface">
            {data.total_tokens.toLocaleString()}
          </p>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Cost trend chart */}
        {costTrendData.length > 0 && (
          <div className="glass-card rounded-2xl p-6">
            <p className="mb-4 text-sm font-medium text-on-surface-variant">
              Chi phí theo ngày
            </p>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart
                data={costTrendData}
                margin={{ top: 4, right: 8, bottom: 4, left: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="var(--color-outline-variant)"
                  opacity={0.4}
                  vertical={false}
                />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={{ stroke: "var(--color-outline-variant)" }}
                />
                <YAxis
                  tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  width={50}
                  tickFormatter={(v) => `$${v}`}
                />
                <Tooltip
                  // eslint-disable-next-line @typescript-eslint/no-explicit-any
                  formatter={(value: any) => [
                    `$${Number(value).toFixed(2)}`,
                    "Chi phí",
                  ]}
                  contentStyle={{
                    backgroundColor: "var(--color-surface-container)",
                    border: "1px solid var(--color-outline-variant)",
                    borderRadius: "8px",
                    fontSize: 12,
                    color: "var(--color-on-surface)",
                  }}
                  labelStyle={{
                    color: "var(--color-on-surface-variant)",
                    marginBottom: 4,
                  }}
                />
                <Bar
                  dataKey="total_cost"
                  fill="var(--color-primary)"
                  radius={[4, 4, 0, 0]}
                  name="Chi phí"
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Token usage by model */}
        {modelTokenData.length > 0 && (
          <div className="glass-card rounded-2xl p-6">
            <p className="mb-4 text-sm font-medium text-on-surface-variant">
              Token theo model
            </p>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart
                data={modelTokenData}
                margin={{ top: 4, right: 8, bottom: 4, left: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="var(--color-outline-variant)"
                  opacity={0.4}
                  vertical={false}
                />
                <XAxis
                  dataKey="model"
                  tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={{ stroke: "var(--color-outline-variant)" }}
                />
                <YAxis
                  tick={{ fill: "var(--color-on-surface-variant)", fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  width={50}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--color-surface-container)",
                    border: "1px solid var(--color-outline-variant)",
                    borderRadius: "8px",
                    fontSize: 12,
                    color: "var(--color-on-surface)",
                  }}
                  labelStyle={{
                    color: "var(--color-on-surface-variant)",
                    marginBottom: 4,
                  }}
                />
                <Legend
                  wrapperStyle={{ fontSize: "12px" }}
                  formatter={(value) =>
                    value === "total_input_tokens"
                      ? "Input tokens"
                      : "Output tokens"
                  }
                />
                <Bar
                  dataKey="total_input_tokens"
                  fill="var(--color-primary)"
                  radius={[4, 4, 0, 0]}
                  name="Input tokens"
                />
                <Bar
                  dataKey="total_output_tokens"
                  fill="var(--color-secondary, var(--color-primary))"
                  radius={[4, 4, 0, 0]}
                  name="Output tokens"
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

const METRIC_CARDS: {
  icon: React.ReactNode;
  label: string;
  key: keyof AdminMetricsResponse;
}[] = [
  {
    icon: <Users className="h-5 w-5 text-primary-deep" />,
    label: "Người dùng",
    key: "user_count",
  },
  {
    icon: <Key className="h-5 w-5 text-primary-deep" />,
    label: "Khóa hoạt động",
    key: "active_key_count",
  },
  {
    icon: <MessageSquare className="h-5 w-5 text-primary-deep" />,
    label: "Phiên chat",
    key: "session_count",
  },
  {
    icon: <Mail className="h-5 w-5 text-primary-deep" />,
    label: "Tin nhắn",
    key: "message_count",
  },
];

export default function MetricsAdminPage() {
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const { data, loading, error, refetch } = useMetrics();
  const { data: feedbackData } = useFeedbackStats();

  useEffect(() => {
    if (data) {
      setLastRefreshed(new Date());
    }
  }, [data]);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    await refetch();
    setRefreshing(false);
  }, [refetch]);

  return (
    <div className="admin-page-shell">
      <div className="admin-page-inner">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h1 className="text-headline-xl font-bold text-on-surface">Số liệu hệ thống</h1>
            <p className="text-body-md mt-1 text-on-surface-variant">
              {lastRefreshed
                ? `Cập nhật lần cuối: ${lastRefreshed.toLocaleTimeString()}`
                : "Đang tải..."}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href={`${process.env.NEXT_PUBLIC_LANGFUSE_HOST ?? "http://localhost:27491"}/project/proj-luat-giao-duc/dashboards`}
              target="_blank"
              rel="noopener noreferrer"
              className="admin-btn-secondary inline-flex items-center gap-1.5 text-sm"
            >
              Langfuse
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
            {!loading && (
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="text-body-md inline-flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-low px-4 py-2.5 font-medium text-on-surface-variant transition-colors hover:bg-surface-container-high disabled:opacity-50"
              >
                <RefreshCw
                  className={`size-4 ${refreshing ? "animate-spin" : ""}`}
                  aria-hidden
                />
                {refreshing ? "Đang làm mới..." : "Làm mới"}
              </button>
            )}
          </div>
        </div>

        {loading ? (
          <MetricsSkeleton />
        ) : error ? (
          <ErrorState message={String(error)} onRetry={handleRefresh} />
        ) : data ? (
          <div className="flex flex-col gap-6">
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {METRIC_CARDS.map((card) => (
                <MetricCard
                  key={card.key}
                  icon={card.icon}
                  label={card.label}
                  value={data[card.key]}
                />
              ))}
            </div>
            {feedbackData && (
              <FeedbackStatsCard
                thumbsUp={feedbackData.thumbs_up}
                thumbsDown={feedbackData.thumbs_down}
                total={feedbackData.total_messages}
              />
            )}
            <EnhancedChartsSection />
            <LangfuseMetricsSection />
          </div>
        ) : null}

        <footer className="text-legal-sm flex flex-col justify-between gap-2 border-t border-outline-variant/25 pt-4 text-on-surface-variant sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ thống</p>
          <p className="text-on-surface-variant/80">Số liệu &amp; biểu đồ</p>
        </footer>
      </div>
    </div>
  );
}
