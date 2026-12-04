"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Beaker,
  Database,
  Eye,
  Loader2,
  CheckCircle,
  XCircle,
  RefreshCw,
  Play,
  AlertTriangle,
  ExternalLink,
  Trash2,
} from "lucide-react";
import type {
  EvalExperimentItem,
  EvalRunRequest,
  EvalDatasetResponse,
} from "@/lib/admin-api";
import {
  getEvaluations,
  getEvalDatasets,
  getEvalDataset,
  runEvaluation,
  deleteDatasetRun,
  deleteDataset,
} from "@/lib/admin-api";
import Link from "next/link";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatScore(value: number | null): string {
  if (value === null) return "—";
  return value.toFixed(2);
}

function scoreColor(value: number | null): string {
  if (value === null) return "text-on-surface-variant";
  if (value >= 0.8) return "text-emerald-500";
  if (value >= 0.5) return "text-amber-500";
  return "text-red-500";
}

function scoreBg(value: number | null): string {
  if (value === null) return "bg-surface-container";
  if (value >= 0.8) return "bg-emerald-100 dark:bg-emerald-900/30";
  if (value >= 0.5) return "bg-amber-100 dark:bg-amber-900/30";
  return "bg-red-100 dark:bg-red-900/30";
}

function scoreBarColor(value: number | null): string {
  if (value === null) return "bg-on-surface-variant/20";
  if (value >= 0.8) return "bg-emerald-500";
  if (value >= 0.5) return "bg-amber-500";
  return "bg-red-500";
}

function formatDate(ts: string | null): string {
  if (!ts) return "—";
  return new Date(ts).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function truncateText(text: string, maxLen = 150): string {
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

function statusBadge(status: string | null): React.ReactNode {
  const s = (status || "unknown").toLowerCase();
  if (s === "completed" || s === "success") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400">
        <CheckCircle className="h-3.5 w-3.5" />
        Hoàn thành
      </span>
    );
  }
  if (s === "running" || s === "started") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-blue-100 px-3 py-1 text-xs font-semibold text-blue-700 dark:bg-blue-900/30 dark:text-blue-400">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Đang chạy
      </span>
    );
  }
  if (s === "failed" || s === "error") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-3 py-1 text-xs font-semibold text-red-700 dark:bg-red-900/30 dark:text-red-400">
        <XCircle className="h-3.5 w-3.5" />
        Thất bại
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-surface-container px-3 py-1 text-xs font-semibold text-on-surface-variant">
      {status || "Không rõ"}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function SkeletonTable() {
  return (
    <>
      {Array.from({ length: 5 }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse flex items-center gap-4 rounded-xl border border-outline-variant bg-surface-container-high p-5"
        >
          <div className="h-6 w-48 rounded bg-surface-container" />
          <div className="h-6 w-28 rounded bg-surface-container" />
          <div className="h-6 w-24 rounded-full bg-surface-container" />
          <div className="h-6 w-20 rounded bg-surface-container" />
        </div>
      ))}
    </>
  );
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-16">
      <Beaker className="mb-4 h-12 w-12 text-on-surface-variant opacity-40" />
      <p className="text-base text-on-surface-variant">
        Chưa có thí nghiệm đánh giá nào. Nhấn &quot;Chạy thí nghiệm&quot; để bắt đầu.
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
    <div className="flex flex-col items-center justify-center py-16">
      <p className="text-base text-error">{message}</p>
      <button
        onClick={onRetry}
        className="admin-btn-primary mt-4 px-5 py-2 text-base font-medium"
      >
        Thử lại
      </button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Experiment Card (table row)
// ---------------------------------------------------------------------------

function ExperimentCard({
  experiment,
  onDelete,
  onViewCases,
}: {
  experiment: EvalExperimentItem;
  onDelete: () => void;
  onViewCases: () => void;
}) {
  const isRunning = experiment.status === "running" || experiment.status === "started";
  const EXCLUDED_METRICS = new Set(["citation_chunk_precision", "citation_chunk_recall", "citation_hallucination_rate"]);
  const metricEntries = experiment.metric_scores
    ? Object.entries(experiment.metric_scores).filter(([k]) => k !== "overall" && !EXCLUDED_METRICS.has(k))
    : [];

  return (
    <div
      className={`glass-card rounded-2xl border border-l-4 border-outline-variant bg-surface p-5 ${
        isRunning
          ? "border-l-blue-500"
          : "border-l-primary-deep"
      }`}
    >
      <div className="mb-3 flex items-center justify-between gap-3">
        <span
          className="flex items-center gap-2 text-base font-semibold text-on-surface"
        >
          <Beaker className={`h-5 w-5 ${isRunning ? "text-blue-500" : "text-primary-deep"}`} />
          {experiment.name || experiment.id}
        </span>
        <div className="flex items-center gap-2">
          {statusBadge(experiment.status)}
          {experiment.dataset_name && !isRunning && (
            <button
              onClick={(e) => { e.stopPropagation(); onViewCases(); }}
              className="rounded-lg p-2 text-on-surface-variant transition-colors hover:bg-surface-container-high hover:text-on-surface"
              title="Xem test case"
            >
              <Database className="h-4 w-4" />
            </button>
          )}
          <button
            onClick={(e) => { e.stopPropagation(); onDelete(); }}
            className="rounded-lg p-2 text-on-surface-variant transition-colors hover:bg-error-container hover:text-error"
            title="Xóa kết quả"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-on-surface-variant">
        {experiment.dataset_name && (
          <span className="inline-flex items-center gap-1.5">
            <Database className="h-4 w-4" />
            {experiment.dataset_name}
          </span>
        )}
        <span>Tổng: <strong className="text-on-surface">{experiment.total_items}</strong> mục</span>
        <span>{formatDate(experiment.started_at)}</span>
      </div>

      {isRunning && (
        <div className="mt-4 flex items-center gap-2 text-sm text-blue-600 dark:text-blue-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Đang xử lý... Nhấn &quot;Làm mới&quot; để cập nhật tiến độ.</span>
        </div>
      )}

      {!isRunning && metricEntries.length > 0 && (
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
          {metricEntries.map(([name, value]) => {
            const labels: Record<string, string> = {
              faithfulness: "Faithfulness",
              answer_relevancy: "Answer Relevancy",
              context_precision: "Context Precision",
              context_recall: "Context Recall",
              citation: "Citation",
              avg_faithfulness: "Faithfulness",
              avg_answer_relevancy: "Answer Relevancy",
              avg_context_precision: "Context Precision",
              avg_context_recall: "Context Recall",
              avg_citation: "Citation",
            };
            const label = labels[name] || name;
            const pct = typeof value === "number" ? Math.round(value * 100) : 0;
            return (
              <div
                key={name}
                className={`rounded-xl p-3 ${scoreBg(value)}`}
              >
                <div className="text-xs font-medium text-on-surface-variant">{label}</div>
                <div className={`mt-1 text-2xl font-bold ${scoreColor(value)}`}>
                  {formatScore(value)}
                </div>
                <div className="mt-2 h-1.5 w-full rounded-full bg-white/40 dark:bg-white/10">
                  <div
                    className={`h-full rounded-full ${scoreBarColor(value)}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Run Experiment Dialog
// ---------------------------------------------------------------------------

function RunExperimentDialog({
  open,
  onOpenChange,
  onRun,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onRun: (req: EvalRunRequest) => Promise<void>;
}) {
  const [datasets, setDatasets] = useState<
    Array<{ name: string; description: string | null }>
  >([]);
  const [datasetsLoading, setDatasetsLoading] = useState(false);
  const [selectedDataset, setSelectedDataset] = useState("");
  const [experimentName, setExperimentName] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;

    let cancelled = false;
    setDatasetsLoading(true);
    getEvalDatasets()
      .then((res) => {
        if (!cancelled) {
          setDatasets(res.items || []);
          setDatasetsLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) setDatasetsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open]);

  const handleRun = async () => {
    if (!selectedDataset || !experimentName.trim()) return;
    setRunning(true);
    setError(null);
    try {
      await onRun({
        dataset_name: selectedDataset,
        experiment_name: experimentName.trim(),
        max_concurrency: 5,
      });
      onOpenChange(false);
      setSelectedDataset("");
      setExperimentName("");
    } catch (err) {
      setError(String(err));
    } finally {
      setRunning(false);
    }
  };

  if (!open) return null;

  return (
    <div className="admin-modal-overlay">
      <div className="admin-modal-content max-w-md p-6">
        <div className="mb-4 flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-900/20 dark:text-amber-300">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Cảnh báo chi phí LLM</p>
            <p className="mt-0.5 text-xs">
              Việc chạy thí nghiệm sẽ gọi API LLM cho từng mục trong tập dữ liệu,
              có thể phát sinh chi phí đáng kể. Hãy xác nhận trước khi tiếp tục.
            </p>
          </div>
        </div>

        <div className="mb-3">
          <label className="mb-1 block text-xs font-medium text-on-surface">
            Tập dữ liệu
          </label>
          {datasetsLoading ? (
            <div className="h-9 animate-pulse rounded-lg bg-surface-container" />
          ) : datasets.length === 0 ? (
            <p className="text-xs text-on-surface-variant">
              Không có tập dữ liệu nào. Hãy tạo tập dữ liệu trên Langfuse trước.
            </p>
          ) : (
            <select
              value={selectedDataset}
              onChange={(e) => setSelectedDataset(e.target.value)}
              className="admin-input w-full"
            >
              <option value="">— Chọn tập dữ liệu —</option>
              {datasets.map((ds) => (
                <option key={ds.name} value={ds.name}>
                  {ds.name}
                  {ds.description ? ` — ${ds.description}` : ""}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="mb-4">
          <label className="mb-1 block text-xs font-medium text-on-surface">
            Tên thí nghiệm
          </label>
          <input
            type="text"
            value={experimentName}
            onChange={(e) => setExperimentName(e.target.value)}
            placeholder="VD: legal-qa-v1-2024"
            className="admin-input w-full placeholder:text-on-surface-variant"
          />
        </div>

        {error && (
          <p className="mb-3 text-xs text-error">{error}</p>
        )}

        <div className="flex justify-end gap-2">
          <button
            onClick={() => onOpenChange(false)}
            className="admin-btn-secondary px-4 py-2 text-sm font-medium"
            disabled={running}
          >
            Hủy
          </button>
          <button
            onClick={handleRun}
            disabled={running || !selectedDataset || !experimentName.trim()}
            className="admin-btn-primary flex items-center gap-1.5 px-4 py-2 text-sm font-medium disabled:opacity-40"
          >
            {running ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Đang chạy…
              </>
            ) : (
              <>
                <Play className="h-4 w-4" />
                Chạy thí nghiệm
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

export default function EvaluationPage() {
  const [experiments, setExperiments] = useState<EvalExperimentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runDialogOpen, setRunDialogOpen] = useState(false);
  const [total, setTotal] = useState(0);

  const fetchExperiments = useCallback(() => {
    setLoading(true);
    setError(null);
    getEvaluations()
      .then((res) => {
        setExperiments(res.items || []);
        setTotal(res.total ?? 0);
        setLoading(false);
      })
      .catch((err) => {
        setError(String(err));
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    fetchExperiments();
  }, [fetchExperiments]);

  // Auto-refresh when there's a running experiment
  useEffect(() => {
    const hasRunning = experiments.some(
      (e) => e.status === "running" || e.status === "started"
    );
    if (!hasRunning) return;

    const interval = setInterval(() => {
      getEvaluations()
        .then((res) => {
          setExperiments(res.items || []);
          setTotal(res.total ?? 0);
        })
        .catch(() => {});
    }, 5000);

    return () => clearInterval(interval);
  }, [experiments]);

  const handleRun = async (req: EvalRunRequest) => {
    await runEvaluation(req);
    fetchExperiments();
  };

  const handleDeleteExperiment = async (exp: EvalExperimentItem) => {
    if (!exp.dataset_name || !exp.name) return;
    if (!confirm(`Xóa kết quả "${exp.name}"?\nHành động này không thể hoàn tác.`)) return;
    try {
      await deleteDatasetRun(exp.dataset_name, exp.name);
      fetchExperiments();
    } catch (err) {
      alert(`Lỗi khi xóa: ${err}`);
    }
  };

  const [viewCasesOpen, setViewCasesOpen] = useState(false);
  const [viewCasesDataset, setViewCasesDataset] = useState<string | null>(null);
  const [viewCasesItems, setViewCasesItems] = useState<EvalDatasetResponse["items"]>([]);
  const [viewCasesLoading, setViewCasesLoading] = useState(false);

  const handleViewCases = async (datasetName: string) => {
    setViewCasesDataset(datasetName);
    setViewCasesOpen(true);
    setViewCasesLoading(true);
    try {
      const res = await getEvalDataset(datasetName, 200);
      setViewCasesItems(res.items || []);
    } catch (err) {
      alert(`Lỗi khi tải: ${err}`);
    } finally {
      setViewCasesLoading(false);
    }
  };

  const handleDeleteDataset = async (datasetName: string) => {
    if (!confirm(`Xóa tập dữ liệu "${datasetName}" và tất cả kết quả?\nHành động này không thể hoàn tác.`)) return;
    try {
      await deleteDataset(datasetName);
      fetchExperiments();
    } catch (err) {
      alert(`Lỗi khi xóa: ${err}`);
    }
  };

  return (
    <>
      <div className="admin-page-shell">
        <div className="admin-page-inner">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-headline-xl font-bold text-on-surface">Đánh giá thí nghiệm</h1>
              <p className="text-body-md mt-1 text-on-surface-variant">
                <span className="font-semibold text-on-surface">{total}</span> thí nghiệm
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={`${process.env.NEXT_PUBLIC_LANGFUSE_HOST ?? "http://localhost:27491"}/project/proj-luat-giao-duc/datasets?pageIndex=0&pageSize=50`}
                target="_blank"
                rel="noopener noreferrer"
                className="admin-btn-secondary inline-flex items-center gap-1.5 text-sm"
              >
                Langfuse
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
              <button
                type="button"
                onClick={fetchExperiments}
                disabled={loading}
                className="text-body-md inline-flex items-center gap-2 rounded-xl border border-outline-variant bg-surface-container-low px-4 py-2.5 font-medium text-on-surface-variant transition-colors hover:bg-surface-container-high disabled:opacity-40"
              >
                <RefreshCw className={`size-4 ${loading ? "animate-spin" : ""}`} aria-hidden />
                {loading ? "Đang tải…" : "Làm mới"}
              </button>
              <button
                type="button"
                onClick={() => setRunDialogOpen(true)}
                className="text-body-md flex items-center justify-center gap-2 rounded-xl bg-primary-container px-5 py-2.5 font-medium text-on-primary shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-[0_0_20px_rgba(26,86,219,0.4)]"
              >
                <Play className="size-4" aria-hidden />
                Chạy thí nghiệm
              </button>
            </div>
          </div>

          <div className="glass-card min-h-[240px] space-y-3 rounded-2xl p-4">
            {loading ? (
              <SkeletonTable />
            ) : error ? (
              <ErrorState message={error} onRetry={fetchExperiments} />
            ) : experiments.length === 0 ? (
              <EmptyState />
            ) : (
              experiments.map((exp) => (
                <ExperimentCard
                  key={exp.id}
                  experiment={exp}
                  onDelete={() => handleDeleteExperiment(exp)}
                  onViewCases={() => handleViewCases(exp.dataset_name || "")}
                />
              ))
            )}
          </div>

          <footer className="text-legal-sm flex flex-col justify-between gap-2 border-t border-outline-variant/25 pt-4 text-on-surface-variant sm:flex-row sm:items-center">
            <p>© {new Date().getFullYear()} Luật Giáo dục AI — quản trị hệ thống</p>
            <p className="text-on-surface-variant/80">Đánh giá LLM / thí nghiệm</p>
          </footer>
        </div>
      </div>

      <RunExperimentDialog
        open={runDialogOpen}
        onOpenChange={setRunDialogOpen}
        onRun={handleRun}
      />

      {/* View Test Cases Dialog */}
      {viewCasesOpen && (
        <div className="admin-modal-overlay" onClick={() => setViewCasesOpen(false)}>
          <div className="admin-modal-content max-w-3xl p-6" onClick={(e) => e.stopPropagation()}>
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Eye className="h-5 w-5 text-primary-deep" />
                <h3 className="text-lg font-semibold text-on-surface">
                  Test case: {viewCasesDataset}
                </h3>
              </div>
              <button
                onClick={() => setViewCasesOpen(false)}
                className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
              >
                <XCircle className="h-5 w-5" />
              </button>
            </div>

            {viewCasesLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <div key={i} className="animate-pulse rounded-xl border border-outline-variant bg-surface-container p-5">
                    <div className="mb-2 h-5 w-3/4 rounded bg-surface-container-high" />
                    <div className="h-4 w-1/2 rounded bg-surface-container-high" />
                  </div>
                ))}
              </div>
            ) : viewCasesItems.length === 0 ? (
              <p className="py-8 text-center text-base text-on-surface-variant">
                Không có test case nào.
              </p>
            ) : (
              <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1">
                {viewCasesItems.map((item, idx) => {
                  const question = String(item.input?.question || "");
                  const expected = String(item.expected_output?.expected_answer || "");
                  const excerpt = String(item.expected_output?.supporting_excerpt || "");
                  return (
                    <div key={item.id || idx} className="rounded-xl border border-outline-variant bg-surface p-5 space-y-3">
                      <div className="flex items-center gap-3">
                        <span className="rounded-full bg-primary-container px-3 py-1 text-sm font-semibold text-on-primary">
                          #{idx + 1}
                        </span>
                        <span className="text-sm text-on-surface-variant">
                          {String(item.expected_output?.reference_doc ?? "").slice(0, 60)}
                        </span>
                      </div>
                      <div>
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant">
                          Câu hỏi:
                        </span>
                        <p className="mt-1.5 text-base text-on-surface">{question}</p>
                      </div>
                      {expected && (
                        <div>
                          <span className="text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant">
                            Đáp án mong đợi:
                          </span>
                          <p className="mt-1.5 text-base text-emerald-600 dark:text-emerald-400">{expected}</p>
                        </div>
                      )}
                      {excerpt && (
                        <div>
                          <span className="text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant">
                            Đoạn trích hỗ trợ:
                          </span>
                          <p className="mt-1.5 text-sm italic text-on-surface-variant">{excerpt}</p>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            <div className="mt-4 flex items-center justify-between border-t border-outline-variant/25 pt-3">
              <span className="text-sm text-on-surface-variant">
                {viewCasesItems.length} test case
              </span>
              {viewCasesDataset && !viewCasesLoading && (
                <button
                  onClick={() => handleDeleteDataset(viewCasesDataset)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-error/30 px-3 py-1.5 text-sm font-medium text-error transition-colors hover:bg-error-container"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Xóa tập dữ liệu
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
