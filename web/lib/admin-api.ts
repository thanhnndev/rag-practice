/**
 * Admin API client — calls FastAPI admin endpoints via the Next.js API proxy.
 * All requests go through /api/proxy/... which attaches the session cookie.
 */

export interface AdminUser {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUser[];
  total: number;
  skip: number;
  limit: number;
}

export interface AdminUserCreateRequest {
  email: string;
  password: string;
  role?: string;
  is_active?: boolean;
}

export interface AdminUserUpdateRequest {
  role?: string;
  is_active?: boolean;
}

const PROXY_BASE = "/api/proxy";

async function adminFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${PROXY_BASE}/${path}`;
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!res.ok) {
    const errorBody = await res.json().catch(() => null);
    const message =
      errorBody?.detail || errorBody?.error || `HTTP ${res.status}`;
    const err = new Error(message) as Error & { status: number };
    err.status = res.status;
    throw err;
  }

  // 204 No Content
  if (res.status === 204) {
    return undefined as T;
  }

  return res.json();
}

/**
 * Fetch a paginated list of users.
 */
export async function listUsers(
  skip = 0,
  limit = 20
): Promise<AdminUserListResponse> {
  return adminFetch<AdminUserListResponse>(
    `api/admin/users?skip=${skip}&limit=${limit}`
  );
}

/**
 * Create a new user.
 */
export async function createUser(
  body: AdminUserCreateRequest
): Promise<AdminUser> {
  return adminFetch<AdminUser>("api/admin/users", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/**
 * Update a user's role or active status.
 */
export async function updateUser(
  userId: string,
  body: AdminUserUpdateRequest
): Promise<AdminUser> {
  return adminFetch<AdminUser>(`api/admin/users/${userId}`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

// ---------------------------------------------------------------------------
// Current user
// ---------------------------------------------------------------------------

export interface MeResponse {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

/**
 * Fetch the currently authenticated user from /api/me.
 * Used by auth-gated UI components (DashboardShell, login redirect).
 */
export async function getMe(): Promise<MeResponse> {
  const res = await fetch("/api/me", {
    credentials: "include",
  });

  if (!res.ok) {
    const errorBody = await res.json().catch(() => null);
    const message =
      errorBody?.detail || errorBody?.error || `HTTP ${res.status}`;
    const err = new Error(message) as Error & { status: number };
    err.status = res.status;
    throw err;
  }

  return res.json();
}

// ---------------------------------------------------------------------------
// API Key management
// ---------------------------------------------------------------------------

export interface AdminKeyItem {
  id: string;
  name: string | null;
  user_id: string;
  user_email: string;
  is_active: boolean;
  created_at: string;
}

export interface AdminKeyListResponse {
  items: AdminKeyItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface AdminKeyCreateRequest {
  user_id: string;
  name?: string;
}

export interface AdminKeyCreateResponse {
  id: string;
  name: string | null;
  raw_key: string | null;
  created_at: string;
}

/**
 * Fetch a paginated list of API keys.
 */
export async function listKeys(
  skip = 0,
  limit = 20
): Promise<AdminKeyListResponse> {
  return adminFetch<AdminKeyListResponse>(
    `api/admin/keys?skip=${skip}&limit=${limit}`
  );
}

/**
 * Create a new API key for a user. Returns the raw key once.
 */
export async function createKey(
  body: AdminKeyCreateRequest
): Promise<AdminKeyCreateResponse> {
  return adminFetch<AdminKeyCreateResponse>("api/admin/keys", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/**
 * Revoke (soft-delete) an API key.
 */
export async function revokeKey(keyId: string): Promise<void> {
  return adminFetch<void>(`api/admin/keys/${keyId}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Metrics dashboard
// ---------------------------------------------------------------------------

export interface AdminMetricsResponse {
  user_count: number;
  active_key_count: number;
  session_count: number;
  message_count: number;
}

/**
 * Fetch system metrics (counts of users, keys, sessions, messages).
 */
export async function getMetrics(): Promise<AdminMetricsResponse> {
  return adminFetch<AdminMetricsResponse>("api/admin/metrics");
}

// ---------------------------------------------------------------------------
// Feedback statistics
// ---------------------------------------------------------------------------

export interface FeedbackStatsResponse {
  total_messages: number;
  with_feedback: number;
  thumbs_up: number;
  thumbs_down: number;
  neutral: number;
}

/**
 * Fetch aggregated feedback statistics from admin API.
 */
export async function getFeedbackStats(): Promise<FeedbackStatsResponse> {
  return adminFetch<FeedbackStatsResponse>("api/admin/feedback-stats");
}

// ---------------------------------------------------------------------------
// Audit logs
// ---------------------------------------------------------------------------

export interface AuditLogEntry {
  id: string;
  user_id: string | null;
  request_id: string;
  method: string;
  path: string;
  status_code: number;
  duration_ms: number;
  ip: string;
  timestamp: string;
}

export interface AuditLogListResponse {
  items: AuditLogEntry[];
  total: number;
  skip: number;
  limit: number;
}

export interface AuditLogFilters {
  user_id?: string;
  method?: string;
  status_code?: number;
  path?: string;
  date_from?: string;
  date_to?: string;
}

/**
 * Fetch a paginated, filtered list of audit log entries.
 */
export async function getAuditLogs(
  skip = 0,
  limit = 50,
  filters?: AuditLogFilters
): Promise<AuditLogListResponse> {
  const params = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });

  if (filters) {
    if (filters.user_id) params.set("user_id", filters.user_id);
    if (filters.method) params.set("method", filters.method);
    if (filters.status_code !== undefined)
      params.set("status_code", String(filters.status_code));
    if (filters.path) params.set("path", filters.path);
    if (filters.date_from) params.set("date_from", filters.date_from);
    if (filters.date_to) params.set("date_to", filters.date_to);
  }

  return adminFetch<AuditLogListResponse>(`api/admin/audit-logs?${params.toString()}`);
}

// ---------------------------------------------------------------------------
// Data Pipeline
// ---------------------------------------------------------------------------

export interface DataPipelineCollection {
  name: string;
  points_count: number;
  vectors_count: number;
  vector_size: number;
  status: string;
}

export interface DataPipelineStatusResponse {
  qdrant_status: string;
  collections: DataPipelineCollection[];
  last_sync: string;
}

/**
 * Fetch Qdrant collection stats for the data pipeline admin panel.
 */
export async function getDataPipelineStatus(): Promise<DataPipelineStatusResponse> {
  return adminFetch<DataPipelineStatusResponse>("api/admin/pipeline");
}

// ---------------------------------------------------------------------------
// Sessions
// ---------------------------------------------------------------------------

export interface AdminSessionListItem {
  id: string;
  user_id: string;
  user_email: string;
  title: string;
  message_count: number;
  total_tokens: number | null;
  created_at: string;
  updated_at: string;
}

export interface AdminSessionListResponse {
  items: AdminSessionListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface AdminSessionDetail {
  id: string;
  user_id: string;
  user_email: string;
  title: string;
  message_count: number;
  total_tokens: number | null;
  created_at: string;
  updated_at: string;
}

export interface AdminMessageDetail {
  id: string;
  session_id: string;
  role: string;
  content: string;
  tool_calls: unknown | null;
  message_metadata: unknown | null;
  feedback: string | null;
  feedback_text?: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number | null;
  created_at: string;
}

/**
 * List sessions for a specific user.
 */
export async function listUserSessions(
  userId: string,
  skip = 0,
  limit = 20
): Promise<AdminSessionListResponse> {
  return adminFetch<AdminSessionListResponse>(
    `api/admin/users/${userId}/sessions?skip=${skip}&limit=${limit}`
  );
}

/**
 * List chat sessions across all users (admin).
 */
export async function listAllAdminSessions(
  skip = 0,
  limit = 20,
  search?: string
): Promise<AdminSessionListResponse> {
  const params = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  if (search?.trim()) {
    params.set("search", search.trim());
  }
  return adminFetch<AdminSessionListResponse>(
    `api/admin/sessions?${params.toString()}`
  );
}

/**
 * Fetch full detail for a specific session.
 */
export async function getSessionDetail(
  sessionId: string
): Promise<AdminSessionDetail> {
  return adminFetch<AdminSessionDetail>(`api/admin/sessions/${sessionId}`);
}

/**
 * Fetch all messages in a session with token usage.
 */
export async function getSessionMessages(
  sessionId: string
): Promise<AdminMessageDetail[]> {
  return adminFetch<AdminMessageDetail[]>(
    `api/admin/sessions/${sessionId}/messages`
  );
}

// ---------------------------------------------------------------------------
// Request Tracing
// ---------------------------------------------------------------------------

export interface TracingEntry {
  request_id: string;
  endpoint: string;
  method: string;
  status_code: number;
  duration_ms: number;
  timestamp: string;
  user_id: string | null;
}

export interface TracingListResponse {
  entries: TracingEntry[];
  total: number;
}

/**
 * Fetch a paginated list of request tracing entries.
 */
export async function getTracing(
  limit = 50,
  offset = 0
): Promise<TracingListResponse> {
  return adminFetch<TracingListResponse>(
    `api/admin/tracing?limit=${limit}&offset=${offset}`
  );
}

// ---------------------------------------------------------------------------
// Admin Feedback
// ---------------------------------------------------------------------------

export interface AdminFeedbackEntry {
  message_id: string;
  session_id: string;
  user_id: string;
  user_email: string;
  role: string;
  content: string;
  feedback: number | null; // 1 = thumbs up, -1 = thumbs down
  feedback_text?: string | null;
  created_at: string;
}

export interface AdminFeedbackResponse {
  items: AdminFeedbackEntry[];
  total: number;
  skip: number;
  limit: number;
}

/**
 * Fetch a paginated, filtered list of feedback entries.
 */
export async function getFeedback(
  skip = 0,
  limit = 20,
  feedback_value?: string,
  search?: string
): Promise<AdminFeedbackResponse> {
  const params = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  if (feedback_value) params.set("feedback_value", feedback_value);
  if (search) params.set("search", search);
  return adminFetch<AdminFeedbackResponse>(`api/admin/feedback?${params.toString()}`);
}

// ---------------------------------------------------------------------------
// Enhanced Metrics
// ---------------------------------------------------------------------------

export interface ResponseTimePercentiles {
  p50: number | null;
  p95: number | null;
  p99: number | null;
}

export interface TokenTrendPoint {
  date: string;
  tokens: number;
}

export interface SessionTrendPoint {
  date: string;
  sessions: number;
}

export interface ErrorRateEntry {
  path: string;
  total: number;
  errors: number;
  error_rate: number;
}

export interface TopEndpoint {
  path: string;
  request_count: number;
}

export interface EnhancedMetricsResponse {
  window: string;
  sample_count: number;
  response_times: ResponseTimePercentiles;
  token_trend: TokenTrendPoint[];
  session_trend: SessionTrendPoint[];
  error_rates: ErrorRateEntry[];
  top_endpoints: TopEndpoint[];
}

/**
 * Fetch enhanced metrics (percentiles, trends, error rates, top endpoints).
 * Optionally specify a time window (e.g., "7d", "30d").
 */
export async function getEnhancedMetrics(
  window?: string
): Promise<EnhancedMetricsResponse> {
  const path = window
    ? `api/admin/metrics/enhanced?window=${window}`
    : "api/admin/metrics/enhanced";
  return adminFetch<EnhancedMetricsResponse>(path);
}

// ---------------------------------------------------------------------------
// Langfuse Tracing Proxy
// ---------------------------------------------------------------------------

export interface LangfuseTraceEntry {
  id: string;
  name: string | null;
  user_id: string | null;
  tags: string[];
  latency_ms: number | null;
  total_cost: number | null;
  model: string | null;
  timestamp: string;
  url: string | null;
}

export interface LangfuseTraceListResponse {
  entries: LangfuseTraceEntry[];
  total: number;
}

export interface LangfuseTraceDetail {
  id: string;
  name: string | null;
  user_id: string | null;
  tags: string[];
  latency_ms: number | null;
  total_cost: number | null;
  model: string | null;
  timestamp: string;
  url: string | null;
  input: string | Record<string, unknown> | null;
  output: string | Record<string, unknown> | null;
  metadata: Record<string, unknown> | null;
}

/**
 * Fetch a paginated list of traces from the Langfuse proxy.
 */
export async function getLangfuseTraces(
  limit = 50,
  offset = 0
): Promise<LangfuseTraceListResponse> {
  return adminFetch<LangfuseTraceListResponse>(
    `api/admin/langfuse-traces?limit=${limit}&offset=${offset}`
  );
}

/**
 * Fetch full detail for a single Langfuse trace.
 */
export async function getLangfuseTraceDetail(
  traceId: string
): Promise<LangfuseTraceDetail> {
  return adminFetch<LangfuseTraceDetail>(
    `api/admin/langfuse-traces/${traceId}`
  );
}

// ---------------------------------------------------------------------------
// Langfuse Observations (Nested Spans)
// ---------------------------------------------------------------------------

export interface LangfuseObservation {
  id: string;
  name: string | null;
  type: string | null;
  start_time: string | null;
  end_time: string | null;
  latency_ms: number | null;
  input: unknown;
  output: unknown;
  metadata: Record<string, unknown> | null;
  model: string | null;
  usage: Record<string, unknown> | null;
  level: string | null;
  status_message: string | null;
  parent_observation_id: string | null;
  total_cost: number | null;
}

export interface LangfuseObservationsResponse {
  observations: LangfuseObservation[];
  total: number;
}

/**
 * Fetch all observations (nested spans) for a single Langfuse trace.
 */
export async function getLangfuseTraceObservations(
  traceId: string
): Promise<LangfuseObservationsResponse> {
  return adminFetch<LangfuseObservationsResponse>(
    `api/admin/langfuse-traces/${traceId}/observations`
  );
}

// ---------------------------------------------------------------------------
// Langfuse Metrics
// ---------------------------------------------------------------------------

export interface LangfuseDailyMetricPoint {
  date: string;
  count_traces: number;
  count_observations: number;
  total_cost: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
}

export interface LangfuseModelMetric {
  model: string;
  total_cost: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
}

export interface LangfuseMetricsResponse {
  total_traces: number;
  total_cost: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  daily: LangfuseDailyMetricPoint[];
  by_model: LangfuseModelMetric[];
  window: string;
}

/**
 * Fetch Langfuse metrics (token usage, cost, trace volume) for a given window.
 */
export async function getLangfuseMetrics(
  window = "7d"
): Promise<LangfuseMetricsResponse> {
  return adminFetch<LangfuseMetricsResponse>(
    `api/admin/langfuse-metrics?window=${window}`
  );
}

// ---------------------------------------------------------------------------
// Admin Logs
// ---------------------------------------------------------------------------

export interface AdminLogEntry {
  timestamp: string;
  level: string;
  message: string;
  request_id: string | null;
  user_id: string | null;
  extra: Record<string, unknown> | null;
}

export interface AdminLogsResponse {
  entries: AdminLogEntry[];
  total: number;
  skip: number;
  limit: number;
}

/**
 * Fetch a paginated, filtered list of JSONL application log entries.
 */
export async function getLogs(
  skip = 0,
  limit = 50,
  level?: string,
  request_id?: string,
  search?: string
): Promise<AdminLogsResponse> {
  const params = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  if (level) params.set("level", level);
  if (request_id) params.set("request_id", request_id);
  if (search) params.set("search", search);
  return adminFetch<AdminLogsResponse>(`api/admin/logs?${params.toString()}`);
}

// ---------------------------------------------------------------------------
// Langfuse Evaluation
// ---------------------------------------------------------------------------

export interface EvalDatasetItem {
  id: string;
  dataset_name: string;
  input: Record<string, unknown>;
  expected_output: Record<string, unknown>;
  created_at: string | null;
}

export interface EvalDatasetResponse {
  name: string;
  description: string | null;
  items: EvalDatasetItem[];
  total_items: number;
}

export interface EvalExperimentItem {
  id: string;
  name: string | null;
  dataset_name: string | null;
  status: string | null;
  avg_score: number | null;
  metric_scores: Record<string, number> | null;
  total_items: number;
  started_at: string | null;
  completed_at: string | null;
}

export interface EvalExperimentListResponse {
  items: EvalExperimentItem[];
  total: number;
}

export interface EvalExperimentScoreItem {
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  expected_output: Record<string, unknown>;
  scores: Record<string, unknown>;
  trace_id: string | null;
}

export interface EvalExperimentDetail {
  id: string;
  name: string | null;
  dataset_name: string | null;
  status: string | null;
  avg_score: number | null;
  total_items: number;
  started_at: string | null;
  completed_at: string | null;
  item_scores: EvalExperimentScoreItem[];
}

export interface EvalRunRequest {
  dataset_name: string;
  experiment_name: string;
  max_concurrency?: number;
}

export interface EvalRunResponse {
  experiment_id: string;
  status: string;
  dataset_name: string;
}

/**
 * Fetch a paginated list of evaluation datasets from Langfuse.
 */
export async function getEvalDatasets(
  limit = 50,
  offset = 0
): Promise<{ items: Array<{ name: string; description: string | null }>; total: number }> {
  return adminFetch(`api/admin/evaluations/datasets?limit=${limit}&offset=${offset}`);
}

/**
 * Fetch detail for a specific dataset including its items.
 */
export async function getEvalDataset(
  name: string,
  limit = 100,
  offset = 0
): Promise<EvalDatasetResponse> {
  return adminFetch<EvalDatasetResponse>(
    `api/admin/evaluations/datasets/${name}?limit=${limit}&offset=${offset}`
  );
}

/**
 * Fetch a paginated list of evaluation experiments.
 */
export async function getEvaluations(
  limit = 50,
  offset = 0
): Promise<EvalExperimentListResponse> {
  return adminFetch<EvalExperimentListResponse>(
    `api/admin/evaluations?limit=${limit}&offset=${offset}`
  );
}

/**
 * Fetch full detail for a specific experiment including per-item scores.
 */
export async function getEvaluationDetail(
  experimentId: string
): Promise<EvalExperimentDetail> {
  return adminFetch<EvalExperimentDetail>(
    `api/admin/evaluations/${experimentId}`
  );
}

/**
 * Trigger a new evaluation experiment run.
 */
export async function runEvaluation(
  body: EvalRunRequest
): Promise<EvalRunResponse> {
  return adminFetch<EvalRunResponse>("api/admin/evaluations/run", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// ---------------------------------------------------------------------------
// RAGAS Evaluation
// ---------------------------------------------------------------------------

export interface EvalGenerateTestCasesRequest {
  num_cases: number;
  output_path?: string;
}

export interface EvalGenerateTestCasesResponse {
  count: number;
  output_path: string;
  status: string;
}

export interface EvalRunRagasRequest {
  dataset_name: string;
  experiment_name: string;
  num_cases: number;
  model: string;
  max_concurrency?: number;
}

export interface EvalRunRagasResponse {
  experiment_id: string;
  experiment_name: string;
  dataset_name: string;
  status: string;
  total_cases: number;
  model: string;
}

/**
 * Generate synthetic test cases from Qdrant chunks.
 */
export async function generateTestCases(
  body: EvalGenerateTestCasesRequest
): Promise<EvalGenerateTestCasesResponse> {
  return adminFetch<EvalGenerateTestCasesResponse>(
    "api/admin/evaluations/generate-test-cases",
    {
      method: "POST",
      body: JSON.stringify(body),
    }
  );
}

/**
 * Run a RAGAS evaluation experiment with Langfuse integration.
 */
export async function runRagasEvaluation(
  body: EvalRunRagasRequest
): Promise<EvalRunRagasResponse> {
  return adminFetch<EvalRunRagasResponse>("api/admin/evaluations/run-ragas", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/**
 * Delete a dataset run (experiment).
 */
export async function deleteDatasetRun(
  datasetName: string,
  runName: string
): Promise<{ status: string; dataset_name: string; run_name: string }> {
  return adminFetch(`api/admin/evaluations/datasets/${encodeURIComponent(datasetName)}/runs/${encodeURIComponent(runName)}`, {
    method: "DELETE",
  });
}

/**
 * Delete a dataset and all its runs.
 */
export async function deleteDataset(
  datasetName: string
): Promise<{ status: string; dataset_name: string }> {
  return adminFetch(`api/admin/evaluations/datasets/${encodeURIComponent(datasetName)}`, {
    method: "DELETE",
  });
}
