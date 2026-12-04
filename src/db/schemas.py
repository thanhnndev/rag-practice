"""Pydantic v2 request/response schemas for authentication and chat sessions."""
from datetime import datetime
from typing import Optional, Union
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class Token(BaseModel):
    """JWT token response."""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Parsed JWT payload data."""
    email: Optional[str] = None
    role: Optional[str] = None


class UserCreate(BaseModel):
    """Request body for user registration."""
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: Optional[str] = Field(default=None, max_length=255)


class UserResponse(BaseModel):
    """User data returned in API responses."""
    id: UUID
    email: str
    full_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime
    email_verification_token: Optional[str] = None  # Only returned on registration

    model_config = {"from_attributes": True}


class ApiKeyCreate(BaseModel):
    """Request body for creating an API key."""
    name: Optional[str] = None


class ApiKeyResponse(BaseModel):
    """API key response — raw_key is only present on initial creation."""
    id: UUID
    name: Optional[str] = None
    raw_key: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RateLimitErrorResponse(BaseModel):
    """429 response when rate limit is exceeded."""
    detail: str = "Rate limit exceeded"
    retry_after: int = Field(description="Seconds until rate limit resets")


# --- Chat Session & Message Schemas ---


class SessionCreate(BaseModel):
    """Request body for creating a chat session."""
    title: str


class MessageCreate(BaseModel):
    """Request body for adding a message to a chat session."""
    role: str
    content: str
    tool_calls: Optional[list] = None
    message_metadata: Optional[dict] = None


class SessionResponse(BaseModel):
    """Chat session data returned in API responses."""
    id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MessageResponse(BaseModel):
    """Chat message data returned in API responses."""
    id: UUID
    session_id: UUID
    role: str
    content: str
    tool_calls: Optional[list]
    message_metadata: Optional[dict]
    feedback: Optional[int] = None
    feedback_text: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class MessageFeedbackUpdate(BaseModel):
    """Request body for updating message feedback (like/dislike).
    feedback=1 to like, -1 to dislike, null to clear.

    feedback_text: optional user comment (max 500 chars). Omit this field to leave
    the stored comment unchanged. Send null to clear the comment when also updating
    feedback, or rely on clearing feedback (null) to clear the comment.
    """
    feedback: Optional[int] = Field(None, ge=-1, le=1)
    feedback_text: Optional[str] = Field(None, max_length=500)


# --- Email Verification Schemas ---


class EmailVerifyResponse(BaseModel):
    """Response for email verification endpoint."""
    valid: bool
    error: Optional[str] = None  # 'invalid' | 'expired' | 'already_verified' | None
    email: Optional[str] = None  # Present when a resend action can safely use it


class ResendVerificationRequest(BaseModel):
    """Request body for resending verification email."""
    email: EmailStr


class ResendVerificationResponse(BaseModel):
    """Response for resend verification email endpoint."""
    message: str


# --- Admin Management Schemas ---


class AdminUserCreate(BaseModel):
    """Admin request to create a new user."""
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: str = "user"
    is_active: bool = True


class AdminUserUpdate(BaseModel):
    """Admin request to update a user's role or active status."""
    is_active: Optional[bool] = None
    role: Optional[str] = None


class AdminUserListResponse(BaseModel):
    """Paginated user list response."""
    items: list[UserResponse]
    total: int
    skip: int
    limit: int


class AdminMetricsResponse(BaseModel):
    """Basic metrics counts for admin dashboard."""
    user_count: int
    active_key_count: int
    session_count: int
    message_count: int


class FeedbackStatsResponse(BaseModel):
    """Feedback statistics aggregated from chat_messages.feedback column."""
    total_messages: int
    with_feedback: int
    thumbs_up: int
    thumbs_down: int
    neutral: int


class AdminTracingEntry(BaseModel):
    """Tracing entry for admin dashboard — derived from AuditLog entries."""
    request_id: str
    endpoint: str
    method: str
    status_code: int
    duration_ms: float
    timestamp: str
    user_id: Optional[str] = None


class AdminSessionListItem(BaseModel):
    """Single session in the admin list — includes message count and token sums."""
    id: UUID
    user_id: UUID
    user_email: str
    title: str
    message_count: int
    total_tokens: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminSessionListResponse(BaseModel):
    """Paginated session list response for a given user."""
    items: list[AdminSessionListItem]
    total: int
    skip: int
    limit: int


class AdminSessionDetail(BaseModel):
    """Full session detail returned by admin session detail endpoint."""
    id: UUID
    user_id: UUID
    user_email: str
    title: str
    message_count: int
    total_tokens: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminKeyCreate(BaseModel):
    """Admin request to create an API key for a user."""
    user_id: str
    name: Optional[str] = None


class AdminKeyListItem(BaseModel):
    """Single API key in the admin list — never includes raw_key."""
    id: UUID
    name: Optional[str] = None
    user_id: UUID
    user_email: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AdminKeyListResponse(BaseModel):
    """Paginated API key list response."""
    items: list[AdminKeyListItem]
    total: int
    skip: int
    limit: int


# --- Audit Log Schemas ---


class AuditLogResponse(BaseModel):
    """Audit log entry returned from admin query endpoint."""
    id: UUID
    user_id: Optional[str] = None
    request_id: str
    method: str
    path: str
    status_code: int
    duration_ms: float
    ip: Optional[str] = None
    timestamp: datetime

    class Config:
        from_attributes = True


class AuditLogListResponse(BaseModel):
    """Paginated audit log list response."""
    items: list[AuditLogResponse]
    total: int
    skip: int
    limit: int


# --- Data Pipeline Schemas ---


class QdrantCollectionInfo(BaseModel):
    """Information about a single Qdrant collection."""
    name: str
    points_count: int
    vectors_count: int
    vector_size: int
    status: str


class DataPipelineStatus(BaseModel):
    """Overall data pipeline status for admin dashboard."""
    qdrant_status: str  # "up", "down", or "unknown"
    collections: list[QdrantCollectionInfo]
    last_sync: str  # ISO timestamp


# --- Admin Feedback & Log Viewer Schemas ---


class AdminFeedbackEntry(BaseModel):
    """Single feedback entry in the admin feedback list."""
    message_id: UUID
    session_id: UUID
    user_id: UUID
    user_email: str
    role: str
    content: str
    feedback: int  # 1 = thumbs up, -1 = thumbs down
    feedback_text: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminFeedbackResponse(BaseModel):
    """Paginated feedback message list response."""
    items: list[AdminFeedbackEntry]
    total: int
    skip: int
    limit: int


class AdminLogEntry(BaseModel):
    """Single JSONL log entry parsed by the log viewer endpoint."""
    timestamp: str
    level: str
    message: str
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    extra: Optional[dict] = None

    model_config = {"from_attributes": True}


class ResponseTimePercentiles(BaseModel):
    """Percentile response times computed from AuditLog.duration_ms values."""
    p50: Optional[float] = None
    p95: Optional[float] = None
    p99: Optional[float] = None


class TokenTrendPoint(BaseModel):
    """Single daily data point for token usage trend."""
    date: str
    tokens: int


class SessionTrendPoint(BaseModel):
    """Single daily data point for session creation trend."""
    date: str
    sessions: int


class ErrorRateEntry(BaseModel):
    """Error rate aggregated by endpoint path."""
    path: str
    total: int
    errors: int
    error_rate: float


class TopEndpoint(BaseModel):
    """Most-requested endpoint by total request count."""
    path: str
    request_count: int


class EnhancedMetricsResponse(BaseModel):
    """Comprehensive metrics derived from AuditLog, ChatMessage, and ChatSession tables."""
    window: str
    sample_count: int
    response_times: ResponseTimePercentiles
    token_trend: list[TokenTrendPoint]
    session_trend: list[SessionTrendPoint]
    error_rates: list[ErrorRateEntry]
    top_endpoints: list[TopEndpoint]


class AdminLogsResponse(BaseModel):
    """Paginated application log list response from JSONL file."""
    entries: list[AdminLogEntry]
    total: int
    skip: int
    limit: int
    level_filter: Optional[str] = None
    search_filter: Optional[str] = None
    date_start: Optional[str] = None
    date_end: Optional[str] = None


# --- Langfuse Tracing Proxy Schemas ---


class LangfuseTraceListItem(BaseModel):
    """Single trace item from Langfuse public API, mapped for admin UI display."""
    id: str
    name: Optional[str] = None
    user_id: Optional[str] = None
    tags: list[str] = []
    latency_ms: Optional[float] = None
    total_cost: Optional[float] = None
    model: Optional[str] = None
    timestamp: str
    url: Optional[str] = None

    model_config = {"from_attributes": True}


class LangfuseTraceListResponse(BaseModel):
    """Paginated trace list response from Langfuse proxy."""
    entries: list[LangfuseTraceListItem]
    total: int


class LangfuseTraceDetailResponse(BaseModel):
    """Full trace detail from Langfuse proxy."""
    id: str
    name: Optional[str] = None
    user_id: Optional[str] = None
    tags: list[str] = []
    latency_ms: Optional[float] = None
    total_cost: Optional[float] = None
    model: Optional[str] = None
    timestamp: str
    url: Optional[str] = None
    input: Optional[Union[str, dict]] = None
    output: Optional[Union[str, dict]] = None
    metadata: Optional[dict] = None

    model_config = {"from_attributes": True}


# --- Langfuse Metrics Proxy Schemas ---


class LangfuseDailyMetricPoint(BaseModel):
    """Single daily metric point from Langfuse /api/public/metrics/daily."""
    date: str
    count_traces: int
    count_observations: int
    total_cost: Optional[float] = None
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int

    model_config = {"from_attributes": True}


class LangfuseModelMetric(BaseModel):
    """Aggregated metrics for a single model."""
    model: str
    total_cost: Optional[float] = None
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int

    model_config = {"from_attributes": True}


class LangfuseMetricsResponse(BaseModel):
    """Aggregated Langfuse metrics response for admin dashboard."""
    total_traces: int
    total_cost: Optional[float] = None
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    daily: list[LangfuseDailyMetricPoint]
    by_model: list[LangfuseModelMetric]
    window: str

    model_config = {"from_attributes": True}


# --- Langfuse Evaluation Schemas ---


class EvalDatasetItem(BaseModel):
    """Single item from a Langfuse evaluation dataset."""
    id: str
    dataset_name: str
    input: dict = Field(default_factory=dict)
    expected_output: dict = Field(default_factory=dict)
    created_at: Optional[str] = None

    model_config = {"from_attributes": True}


class EvalDatasetResponse(BaseModel):
    """Full dataset response with items."""
    name: str
    description: Optional[str] = None
    items: list[EvalDatasetItem]
    total_items: int

    model_config = {"from_attributes": True}


class EvalExperimentItem(BaseModel):
    """Single experiment in the evaluation list."""
    id: str
    name: Optional[str] = None
    dataset_name: Optional[str] = None
    status: Optional[str] = None
    avg_score: Optional[float] = None
    metric_scores: Optional[dict[str, float]] = None
    total_items: int = 0
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

    model_config = {"from_attributes": True}


class EvalExperimentScoreItem(BaseModel):
    """Per-item score within an experiment detail."""
    input: dict = Field(default_factory=dict)
    output: dict = Field(default_factory=dict)
    expected_output: dict = Field(default_factory=dict)
    scores: dict = Field(default_factory=dict)
    trace_id: Optional[str] = None

    model_config = {"from_attributes": True}


class EvalExperimentDetail(BaseModel):
    """Full experiment detail with per-item scores."""
    id: str
    name: Optional[str] = None
    dataset_name: Optional[str] = None
    status: Optional[str] = None
    avg_score: Optional[float] = None
    total_items: int = 0
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    item_scores: list[EvalExperimentScoreItem] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class EvalRunRequest(BaseModel):
    """Request to trigger a new evaluation experiment."""
    dataset_name: str
    experiment_name: str
    max_concurrency: int = 5


class EvalRunResponse(BaseModel):
    """Response after triggering an experiment run."""
    experiment_id: str
    status: str
    dataset_name: str

    model_config = {"from_attributes": True}


class EvalScoreItem(BaseModel):
    """Single score entry from Langfuse scores API."""
    trace_id: str
    name: str
    value: float
    comment: Optional[str] = None
    source: Optional[str] = None

    model_config = {"from_attributes": True}


class EvalGenerateTestCasesRequest(BaseModel):
    """Request to generate synthetic test cases."""
    num_cases: int = 20
    output_path: Optional[str] = None


class EvalGenerateTestCasesResponse(BaseModel):
    """Response after generating test cases."""
    count: int
    output_path: str
    status: str


class EvalRunRagasRequest(BaseModel):
    """Request to run a RAGAS evaluation experiment."""
    dataset_name: str = "legal-qa-ragas"
    experiment_name: str = ""
    num_cases: int = 20
    model: str = "gpt-4o-mini"
    max_concurrency: int = 3


class EvalRunRagasResponse(BaseModel):
    """Response after running a RAGAS experiment."""
    experiment_id: str
    experiment_name: str
    dataset_name: str
    status: str
    total_cases: int
    model: str
