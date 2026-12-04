"""Admin-only API router for user and API key management."""
import asyncio
import httpx
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import cast as sql_cast, func, Integer, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.auth import hash_api_key, hash_password, require_admin
from src.core.config import LANGFUSE_ENABLED, LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, QDRANT_BASE_URL
from src.core.config import QDRANT_API_KEY
from src.core.langfuse_api import fetch_pages, parse_io
from src.db.database import get_db
from src.db.models import ApiKey, AuditLog, ChatMessage, ChatSession, User, UserRole
from src.db.schemas import (
    AdminFeedbackEntry,
    AdminFeedbackResponse,
    AdminKeyCreate,
    AdminKeyListItem,
    AdminKeyListResponse,
    AdminLogEntry,
    AdminLogsResponse,
    AdminMetricsResponse,
    AdminSessionDetail,
    AdminSessionListItem,
    AdminSessionListResponse,
    AdminTracingEntry,
    AdminUserCreate,
    AdminUserListResponse,
    AdminUserUpdate,
    ApiKeyResponse,
    DataPipelineStatus,
    EnhancedMetricsResponse,
    ErrorRateEntry,
    FeedbackStatsResponse,
    LangfuseDailyMetricPoint,
    LangfuseMetricsResponse,
    LangfuseModelMetric,
    LangfuseTraceDetailResponse,
    LangfuseTraceListItem,
    LangfuseTraceListResponse,
    MessageResponse,
    QdrantCollectionInfo,
    ResponseTimePercentiles,
    SessionTrendPoint,
    TokenTrendPoint,
    TopEndpoint,
    UserResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return a paginated list of all users. Excludes hashed_password."""
    total = db.query(User).count()
    users = (
        db.query(User)
        .order_by(User.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    logger.info(
        "Admin listed users",
        extra={
            "event": "admin_list_users",
            "user_id": current_user.id,
            "action": "list_users",
            "total": total,
            "skip": skip,
            "limit": limit,
        },
    )

    return AdminUserListResponse(
        items=[UserResponse.model_validate(u) for u in users],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    body: AdminUserCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a new user with email/password. Returns 201."""
    # Validate role
    try:
        role_enum = UserRole(body.role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {body.role}. Must be one of: admin, user",
        )

    try:
        user = User(
            email=body.email,
            hashed_password=hash_password(body.password),
            role=role_enum,
            is_active=body.is_active,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    logger.info(
        "Admin created user",
        extra={
            "event": "admin_create_user",
            "user_id": current_user.id,
            "action": "create_user",
            "target_user_id": user.id,
            "role": user.role.value if hasattr(user.role, "value") else user.role,
        },
    )

    return UserResponse.model_validate(user)


@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    body: AdminUserUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Update a user's role or active status. Returns 404 if not found."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if body.is_active is not None:
        user.is_active = body.is_active

    if body.role is not None:
        try:
            user.role = UserRole(body.role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role: {body.role}. Must be one of: admin, user",
            )

    db.commit()
    db.refresh(user)

    logger.info(
        "Admin updated user",
        extra={
            "event": "admin_update_user",
            "user_id": current_user.id,
            "action": "update_user",
            "target_user_id": user.id,
        },
    )

    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# API key management
# ---------------------------------------------------------------------------


@router.get("/keys", response_model=AdminKeyListResponse)
def list_keys(
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return a paginated list of all API keys with user email. Never includes raw_key."""
    total = db.query(ApiKey).count()
    keys = (
        db.query(ApiKey)
        .join(User, ApiKey.user_id == User.id)
        .with_entities(
            ApiKey.id,
            ApiKey.name,
            ApiKey.user_id,
            User.email.label("user_email"),
            ApiKey.is_active,
            ApiKey.created_at,
        )
        .order_by(ApiKey.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    logger.info(
        "Admin listed API keys",
        extra={
            "event": "admin_list_keys",
            "user_id": current_user.id,
            "action": "list_keys",
            "total": total,
            "skip": skip,
            "limit": limit,
        },
    )

    return AdminKeyListResponse(
        items=[
            AdminKeyListItem(
                id=row.id,
                name=row.name,
                user_id=row.user_id,
                user_email=row.user_email,
                is_active=row.is_active,
                created_at=row.created_at,
            )
            for row in keys
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/keys", response_model=ApiKeyResponse, status_code=status.HTTP_201_CREATED)
def create_key_for_user(
    body: AdminKeyCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create an API key for any user. Returns raw key once."""
    user = db.query(User).filter(User.id == body.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    raw_key = secrets.token_urlsafe(32)
    key_hash = hash_api_key(raw_key)

    name = body.name
    api_key = ApiKey(
        user_id=body.user_id,
        key_hash=key_hash,
        name=name,
    )
    db.add(api_key)
    db.commit()
    db.refresh(api_key)

    logger.info(
        "Admin created API key for user",
        extra={
            "event": "admin_create_key",
            "user_id": current_user.id,
            "action": "create_key",
            "target_user_id": body.user_id,
            "key_id": api_key.id,
        },
    )

    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        raw_key=raw_key,
        created_at=api_key.created_at,
    )


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_key(
    key_id: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Soft-delete any API key (set is_active=False). Returns 404 if not found."""
    api_key = db.query(ApiKey).filter(ApiKey.id == key_id).first()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    api_key.is_active = False
    db.commit()

    logger.info(
        "Admin deleted API key",
        extra={
            "event": "admin_delete_key",
            "user_id": current_user.id,
            "action": "delete_key",
            "key_id": key_id,
        },
    )


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


@router.get("/metrics", response_model=AdminMetricsResponse)
def get_metrics(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return basic counts from the database."""
    user_count = db.query(User).count()
    active_key_count = db.query(ApiKey).filter(ApiKey.is_active == True).count()
    session_count = db.query(ChatSession).count()
    message_count = db.query(ChatMessage).count()

    logger.info(
        "Admin requested metrics",
        extra={
            "event": "admin_metrics",
            "user_id": current_user.id,
            "action": "get_metrics",
            "user_count": user_count,
            "active_key_count": active_key_count,
            "session_count": session_count,
            "message_count": message_count,
        },
    )

    return AdminMetricsResponse(
        user_count=user_count,
        active_key_count=active_key_count,
        session_count=session_count,
        message_count=message_count,
    )


@router.get("/metrics/enhanced", response_model=EnhancedMetricsResponse)
def get_enhanced_metrics(
    window: str = "7d",
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return enhanced metrics with response time percentiles, error rates, token/session trends, and top endpoints.

    Query params:
        window: time window — "7d" (default) or "30d"
    """
    # Parse window
    if window == "30d":
        days = 30
    elif window == "7d":
        days = 7
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="window must be '7d' or '30d'",
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # --- Response time percentiles ---
    # Extract duration_ms values within window and compute percentiles in-memory
    duration_rows = (
        db.query(AuditLog.duration_ms)
        .filter(AuditLog.timestamp >= cutoff)
        .all()
    )
    sample_count = len(duration_rows)
    values = sorted([row[0] for row in duration_rows])

    def percentile(data: list[float], p: float) -> Optional[float]:
        if not data:
            return None
        idx = int(len(data) * p)
        # Clamp to last valid index
        if idx >= len(data):
            idx = len(data) - 1
        return data[idx]

    p50 = percentile(values, 0.50)
    p95 = percentile(values, 0.95)
    p99 = percentile(values, 0.99)

    # --- Error rates by endpoint ---
    # GROUP BY path where status_code >= 400
    error_rate_rows = (
        db.query(
            AuditLog.path,
            func.count(AuditLog.id).label("total"),
            func.sum(
                sql_cast(AuditLog.status_code >= 400, Integer)
            ).label("errors"),
        )
        .filter(AuditLog.timestamp >= cutoff)
        .group_by(AuditLog.path)
        .all()
    )
    error_rates = []
    for row in error_rate_rows:
        total = row.total or 0
        errors = row.errors or 0
        error_rates.append(
            ErrorRateEntry(
                path=row.path,
                total=total,
                errors=errors,
                error_rate=round(errors / total, 4) if total > 0 else 0.0,
            )
        )

    # --- Token usage trends ---
    # Daily sums of ChatMessage.total_tokens within window
    # LEFT JOIN with ChatSession to get message dates
    token_trend_rows = (
        db.query(
            func.date(ChatMessage.created_at).label("date"),
            func.coalesce(func.sum(ChatMessage.total_tokens), 0).label("tokens"),
        )
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatMessage.created_at >= cutoff)
        .group_by(func.date(ChatMessage.created_at))
        .order_by(func.date(ChatMessage.created_at))
        .all()
    )
    token_trend = [
        TokenTrendPoint(date=str(row.date), tokens=row.tokens or 0)
        for row in token_trend_rows
    ]

    # --- Session creation trends ---
    # Daily counts of ChatSession.created_at within window
    session_trend_rows = (
        db.query(
            func.date(ChatSession.created_at).label("date"),
            func.count(ChatSession.id).label("sessions"),
        )
        .filter(ChatSession.created_at >= cutoff)
        .group_by(func.date(ChatSession.created_at))
        .order_by(func.date(ChatSession.created_at))
        .all()
    )
    session_trend = [
        SessionTrendPoint(date=str(row.date), sessions=row.sessions or 0)
        for row in session_trend_rows
    ]

    # --- Top endpoints ---
    # GROUP BY path, COUNT ORDER BY DESC LIMIT 10
    top_endpoint_rows = (
        db.query(
            AuditLog.path,
            func.count(AuditLog.id).label("request_count"),
        )
        .filter(AuditLog.timestamp >= cutoff)
        .group_by(AuditLog.path)
        .order_by(func.count(AuditLog.id).desc())
        .limit(10)
        .all()
    )
    top_endpoints = [
        TopEndpoint(path=row.path, request_count=row.request_count)
        for row in top_endpoint_rows
    ]

    logger.info(
        "Admin requested enhanced metrics",
        extra={
            "event": "admin_enhanced_metrics",
            "user_id": current_user.id,
            "window": window,
            "sample_count": sample_count,
            "p50": p50,
            "p95": p95,
            "p99": p99,
            "token_trend_points": len(token_trend),
            "session_trend_points": len(session_trend),
        },
    )

    return EnhancedMetricsResponse(
        window=window,
        sample_count=sample_count,
        response_times=ResponseTimePercentiles(p50=p50, p95=p95, p99=p99),
        token_trend=token_trend,
        session_trend=session_trend,
        error_rates=error_rates,
        top_endpoints=top_endpoints,
    )


# ---------------------------------------------------------------------------
# Tracing
# ---------------------------------------------------------------------------

@router.get("/feedback-stats", response_model=FeedbackStatsResponse)
def get_feedback_stats(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return aggregated feedback counts from chat_messages."""
    total_messages = db.query(func.count(ChatMessage.id)).scalar() or 0
    with_feedback = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.feedback.isnot(None)
    ).scalar() or 0
    thumbs_up = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.feedback == 1
    ).scalar() or 0
    thumbs_down = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.feedback == -1
    ).scalar() or 0
    neutral = total_messages - with_feedback

    logger.info(
        "Admin requested feedback stats",
        extra={
            "event": "admin_feedback_stats",
            "user_id": current_user.id,
            "total_messages": total_messages,
            "thumbs_up": thumbs_up,
            "thumbs_down": thumbs_down,
        },
    )

    return FeedbackStatsResponse(
        total_messages=total_messages,
        with_feedback=with_feedback,
        thumbs_up=thumbs_up,
        thumbs_down=thumbs_down,
        neutral=neutral,
    )


# ---------------------------------------------------------------------------
# Tracing
# ---------------------------------------------------------------------------


@router.get("/tracing")
def get_tracing(
    limit: int = 50,
    offset: int = 0,
    method: Optional[str] = None,
    status_code: Optional[int] = None,
    path: Optional[str] = None,
    user_id: Optional[str] = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return tracing entries derived from audit logs."""
    # Validate pagination
    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="limit must be between 1 and 200",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="offset must be >= 0",
        )

    query = db.query(AuditLog).order_by(AuditLog.timestamp.desc())

    # Apply filters
    if method:
        query = query.filter(AuditLog.method == method)
    if status_code:
        query = query.filter(AuditLog.status_code == status_code)
    if path:
        query = query.filter(AuditLog.path.contains(path))
    if user_id:
        query = query.filter(AuditLog.user_id == user_id)

    total = query.count()
    logs = query.offset(offset).limit(limit).all()

    logger.info(
        "Admin requested tracing",
        extra={
            "event": "admin_tracing",
            "user_id": current_user.id,
            "action": "get_tracing",
            "limit": limit,
            "offset": offset,
            "total": total,
        },
    )

    entries = [
        AdminTracingEntry(
            request_id=log.request_id,
            endpoint=log.path,
            method=log.method,
            status_code=log.status_code,
            duration_ms=log.duration_ms,
            timestamp=log.timestamp.isoformat(),
            user_id=log.user_id,
        )
        for log in logs
    ]

    return {
        "entries": [e.model_dump() for e in entries],
        "total": total,
    }


# ---------------------------------------------------------------------------
# Langfuse Tracing Proxy
# ---------------------------------------------------------------------------


_ROOT_FIELDS = "core,basic,metrics,trace_context"
_FULL_FIELDS = "core,basic,io,model,usage,metrics,metadata,trace_context"


def _langfuse_auth() -> tuple[str, str]:
    return (LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY)


def _latency_ms(observation: dict) -> Optional[float]:
    seconds = observation.get("latency")
    return None if seconds is None else round(seconds * 1000, 1)


def _generation_summary(observations: list[dict]) -> tuple[Optional[str], Optional[float]]:
    """Model name and summed cost of a trace's observations."""
    model = next((o.get("model") for o in observations if o.get("model")), None)
    costs = [o["totalCost"] for o in observations if o.get("totalCost") is not None]
    return model, (sum(costs) if costs else None)


def _map_langfuse_trace(root: dict, generations: Optional[list[dict]] = None) -> LangfuseTraceListItem:
    """Map a trace's root observation (plus its generations) to our response model."""
    model, cost = _generation_summary(generations or [])
    return LangfuseTraceListItem(
        id=root.get("traceId", ""),
        name=root.get("traceName") or root.get("name"),
        user_id=root.get("userId") or None,
        tags=root.get("tags") or [],
        latency_ms=_latency_ms(root),
        total_cost=cost,
        model=model,
        timestamp=root.get("startTime") or "",
        url=None,
    )


def _map_langfuse_observation(obs: dict) -> dict:
    return {
        "id": obs.get("id", ""),
        "name": obs.get("name"),
        "type": obs.get("type"),  # SPAN, GENERATION, TOOL, AGENT, CHAIN, ...
        "start_time": obs.get("startTime"),
        "end_time": obs.get("endTime"),
        "latency_ms": _latency_ms(obs),
        "input": parse_io(obs.get("input")),
        "output": parse_io(obs.get("output")),
        "metadata": obs.get("metadata"),
        "model": obs.get("model") or None,
        "usage": {
            "input": obs.get("inputUsage") or 0,
            "output": obs.get("outputUsage") or 0,
            "total": (obs.get("inputUsage") or 0) + (obs.get("outputUsage") or 0),
        } if obs.get("type") == "GENERATION" else None,
        "level": obs.get("level"),
        "status_message": obs.get("statusMessage") or None,
        "parent_observation_id": obs.get("parentObservationId"),
        "total_cost": obs.get("totalCost"),
    }


async def _fetch_trace_observations(client: httpx.AsyncClient, trace_id: str) -> list[dict]:
    rows, _ = await fetch_pages(
        client,
        f"{LANGFUSE_HOST}/api/public/v2/observations",
        {"traceId": trace_id, "fields": _FULL_FIELDS},
        _langfuse_auth(),
    )
    return sorted(rows, key=lambda o: o.get("startTime") or "")


@router.get("/langfuse-traces")
async def get_langfuse_traces(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(require_admin),
):
    """Return a paginated list of traces from Langfuse public API.

    When LANGFUSE_ENABLED is False, returns an empty list (graceful degradation).
    Returns 502 if Langfuse is unreachable or auth fails.
    """
    # Validate pagination
    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="limit must be between 1 and 200",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="offset must be >= 0",
        )

    # Graceful degradation: Langfuse not configured
    if not LANGFUSE_ENABLED:
        logger.info(
            "Langfuse tracing: not configured, returning empty list",
            extra={
                "event": "admin_langfuse_traces",
                "user_id": str(current_user.id),
                "langfuse_enabled": False,
                "total": 0,
            },
        )
        return LangfuseTraceListResponse(entries=[], total=0)

    start = __import__("time").monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            url = f"{LANGFUSE_HOST}/api/public/v2/observations"
            # The v2 API is cursor based: read up to the requested window and slice it.
            roots, next_cursor = await fetch_pages(
                client,
                url,
                {"isRootObservation": "true", "fields": _ROOT_FIELDS},
                _langfuse_auth(),
                max_items=offset + limit,
            )
            page = roots[offset:offset + limit]
            generations: dict[str, list[dict]] = {}
            if page:
                trace_filter = [
                    {"type": "stringOptions", "column": "traceId", "operator": "any of",
                     "value": [root.get("traceId") for root in page]},
                    {"type": "stringOptions", "column": "type", "operator": "any of", "value": ["GENERATION"]},
                ]
                rows, _ = await fetch_pages(
                    client,
                    url,
                    {"filter": json.dumps(trace_filter), "fields": "core,basic,model,usage"},
                    _langfuse_auth(),
                )
                for row in rows:
                    generations.setdefault(row.get("traceId"), []).append(row)

        latency_ms = int((__import__("time").monotonic() - start) * 1000)
        # No total count is available; "one more" tells the UI another page exists.
        total_items = len(roots) + (1 if next_cursor else 0)
        entries = [_map_langfuse_trace(root, generations.get(root.get("traceId"))) for root in page]

        logger.info(
            "Langfuse traces fetched successfully",
            extra={
                "event": "admin_langfuse_traces",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "latency_ms": latency_ms,
                "total": total_items,
                "returned": len(entries),
            },
        )

        return LangfuseTraceListResponse(entries=entries, total=total_items)

    except httpx.TimeoutException:
        logger.error(
            "Langfuse tracing: request timed out",
            extra={
                "event": "admin_langfuse_traces",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "timeout",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse request timed out",
        )
    except httpx.HTTPStatusError as e:
        logger.error(
            "Langfuse tracing: HTTP error",
            extra={
                "event": "admin_langfuse_traces",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "http_error",
                "status_code": e.response.status_code,
                "error_message": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse API error",
        )
    except httpx.RequestError as e:
        logger.error(
            "Langfuse tracing: request failed",
            extra={
                "event": "admin_langfuse_traces",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "request_error",
                "error_message": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse unreachable",
        )


@router.get("/langfuse-traces/{trace_id}")
async def get_langfuse_trace_detail(
    trace_id: str,
    current_user: User = Depends(require_admin),
):
    """Return full detail for a single Langfuse trace.

    When LANGFUSE_ENABLED is False, returns empty detail.
    Returns 502 if Langfuse is unreachable or auth fails.
    """
    # Graceful degradation: Langfuse not configured
    if not LANGFUSE_ENABLED:
        logger.info(
            "Langfuse trace detail: not configured",
            extra={
                "event": "admin_langfuse_trace_detail",
                "user_id": str(current_user.id),
                "trace_id": trace_id,
                "langfuse_enabled": False,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Langfuse tracing is not configured",
        )

    start = __import__("time").monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            observations = await _fetch_trace_observations(client, trace_id)

        if not observations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found in Langfuse",
            )

        latency_ms = int((__import__("time").monotonic() - start) * 1000)

        root = next(
            (o for o in observations if o.get("isRootObservation") or not o.get("parentObservationId")),
            observations[0],
        )
        summary = _map_langfuse_trace(root, observations)
        trace_input = parse_io(root.get("input"))
        trace_output = parse_io(root.get("output"))
        detail = LangfuseTraceDetailResponse(
            **summary.model_dump(),
            input=trace_input if isinstance(trace_input, dict) else root.get("input"),
            output=trace_output if isinstance(trace_output, dict) else root.get("output"),
            metadata=root.get("metadata"),
        )

        logger.info(
            "Langfuse trace detail fetched",
            extra={
                "event": "admin_langfuse_trace_detail",
                "user_id": str(current_user.id),
                "trace_id": trace_id,
                "langfuse_host": LANGFUSE_HOST,
                "latency_ms": latency_ms,
            },
        )

        return detail

    except httpx.TimeoutException:
        logger.error(
            "Langfuse trace detail: request timed out",
            extra={
                "event": "admin_langfuse_trace_detail",
                "user_id": str(current_user.id),
                "trace_id": trace_id,
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "timeout",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse request timed out",
        )
    except httpx.HTTPStatusError as e:
        logger.error(
            "Langfuse trace detail: HTTP error",
            extra={
                "event": "admin_langfuse_trace_detail",
                "user_id": str(current_user.id),
                "trace_id": trace_id,
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "http_error",
                "status_code": e.response.status_code,
                "error_message": str(e),
            },
        )
        if e.response.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found in Langfuse",
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse API error",
        )
    except httpx.RequestError as e:
        logger.error(
            "Langfuse trace detail: request failed",
            extra={
                "event": "admin_langfuse_trace_detail",
                "user_id": str(current_user.id),
                "trace_id": trace_id,
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "request_error",
                "error_message": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse unreachable",
        )


# ---------------------------------------------------------------------------
# Langfuse Observations (Nested Spans) Proxy
# ---------------------------------------------------------------------------


@router.get("/langfuse-traces/{trace_id}/observations")
async def get_langfuse_trace_observations(
    trace_id: str,
    current_user: User = Depends(require_admin),
):
    """Return all observations (nested spans) for a single Langfuse trace.

    This powers the span tree view in the admin tracing detail sheet.
    When LANGFUSE_ENABLED is False, returns empty list.
    Returns 502 if Langfuse is unreachable or auth fails.
    """
    if not LANGFUSE_ENABLED:
        return {"observations": [], "total": 0}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            rows = await _fetch_trace_observations(client, trace_id)

        observations = [_map_langfuse_observation(obs) for obs in rows]
        return {"observations": observations, "total": len(observations)}

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found in Langfuse",
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse API error",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse unreachable",
        )


# ---------------------------------------------------------------------------
# Langfuse Metrics Proxy
# ---------------------------------------------------------------------------


def _empty_langfuse_metrics(window: str) -> LangfuseMetricsResponse:
    """Return a zeroed LangfuseMetricsResponse when Langfuse is not configured."""
    return LangfuseMetricsResponse(
        total_traces=0,
        total_cost=None,
        total_input_tokens=0,
        total_output_tokens=0,
        total_tokens=0,
        daily=[],
        by_model=[],
        window=window,
    )


@router.get("/langfuse-metrics", response_model=LangfuseMetricsResponse)
async def get_langfuse_metrics(
    window: str = "7d",
    current_user: User = Depends(require_admin),
):
    """Return aggregated token usage, cost, and trace volume from Langfuse.

    Query params:
        window: time window — "7d" (default) or "30d"

    When LANGFUSE_ENABLED is False, returns empty metrics (graceful degradation).
    Returns 502 if Langfuse is unreachable or auth fails.
    """
    # Validate window
    if window == "30d":
        days = 30
    elif window == "7d":
        days = 7
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="window must be '7d' or '30d'",
        )

    # Graceful degradation: Langfuse not configured
    if not LANGFUSE_ENABLED:
        logger.info(
            "Langfuse metrics: not configured, returning empty response",
            extra={
                "event": "admin_langfuse_metrics",
                "user_id": str(current_user.id),
                "langfuse_enabled": False,
                "window": window,
                "daily_point_count": 0,
                "model_count": 0,
                "latency_ms": 0,
            },
        )
        return _empty_langfuse_metrics(window)

    # Compute time window
    now = datetime.now(timezone.utc)
    from_ts = now - timedelta(days=days)
    from_timestamp = from_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    to_timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    start = __import__("time").monotonic()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:

            async def query(dimensions: list, measures: list, filters: list) -> list[dict]:
                spec = {
                    "view": "observations",
                    "dimensions": [{"field": name} for name in dimensions],
                    "metrics": [{"measure": m, "aggregation": a} for m, a in measures],
                    "timeDimension": {"granularity": "day"},
                    "filters": filters,
                    "fromTimestamp": from_timestamp,
                    "toTimestamp": to_timestamp,
                }
                resp = await client.get(
                    f"{LANGFUSE_HOST}/api/public/v2/metrics",
                    params={"query": json.dumps(spec)},
                    auth=_langfuse_auth(),
                )
                resp.raise_for_status()
                return resp.json().get("data") or []

            volume = await query([], [("count", "count"), ("traceId", "uniq")], [])
            usage = await query(
                ["providedModelName"],
                [("inputTokens", "sum"), ("outputTokens", "sum"), ("totalCost", "sum")],
                [{"type": "stringOptions", "column": "type", "operator": "any of", "value": ["GENERATION"]}],
            )

        latency_ms = int((__import__("time").monotonic() - start) * 1000)

        def add_cost(current: Optional[float], value) -> Optional[float]:
            return current if value is None else (current or 0.0) + float(value)

        days_agg: dict[str, dict] = {}
        model_agg: dict[str, dict] = {}

        def empty() -> dict:
            return {"cost": None, "input": 0, "output": 0, "traces": 0, "observations": 0}

        for row in volume:
            day = days_agg.setdefault(str(row.get("time_dimension", ""))[:10], empty())
            day["traces"] += int(row.get("uniq_traceId") or 0)
            day["observations"] += int(row.get("count_count") or 0)

        for row in usage:
            # Token sums arrive as strings or numbers. Totals are input + output:
            # the API's totalTokens also adds provider cache-detail counters.
            input_tokens = int(row.get("sum_inputTokens") or 0)
            output_tokens = int(row.get("sum_outputTokens") or 0)
            cost = row.get("sum_totalCost")
            if not (input_tokens or output_tokens or cost):
                continue  # empty day buckets
            targets = [
                days_agg.setdefault(str(row.get("time_dimension", ""))[:10], empty()),
                model_agg.setdefault(row.get("providedModelName") or "unknown", empty()),
            ]
            for target in targets:
                target["input"] += input_tokens
                target["output"] += output_tokens
                target["cost"] = add_cost(target["cost"], cost)

        parsed_daily = [
            LangfuseDailyMetricPoint(
                date=date,
                count_traces=agg["traces"],
                count_observations=agg["observations"],
                total_cost=agg["cost"],
                total_input_tokens=agg["input"],
                total_output_tokens=agg["output"],
                total_tokens=agg["input"] + agg["output"],
            )
            for date, agg in sorted(days_agg.items(), reverse=True)
            if agg["observations"] or agg["input"] or agg["output"]
        ]
        by_model = [
            LangfuseModelMetric(
                model=model_name,
                total_cost=agg["cost"],
                total_input_tokens=agg["input"],
                total_output_tokens=agg["output"],
                total_tokens=agg["input"] + agg["output"],
            )
            for model_name, agg in sorted(model_agg.items())
        ]

        total_traces = sum(point.count_traces for point in parsed_daily)
        total_input_tokens = sum(point.total_input_tokens for point in parsed_daily)
        total_output_tokens = sum(point.total_output_tokens for point in parsed_daily)
        total_tokens = total_input_tokens + total_output_tokens
        total_cost: Optional[float] = None
        for point in parsed_daily:
            total_cost = add_cost(total_cost, point.total_cost)

        result = LangfuseMetricsResponse(
            total_traces=total_traces,
            total_cost=total_cost,
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
            total_tokens=total_tokens,
            daily=parsed_daily,
            by_model=by_model,
            window=window,
        )

        logger.info(
            "Langfuse metrics fetched successfully",
            extra={
                "event": "admin_langfuse_metrics",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "window": window,
                "daily_point_count": len(parsed_daily),
                "model_count": len(by_model),
                "latency_ms": latency_ms,
                "total_traces": total_traces,
                "total_tokens": total_tokens,
            },
        )

        return result

    except httpx.TimeoutException:
        logger.error(
            "Langfuse metrics: request timed out",
            extra={
                "event": "admin_langfuse_metrics",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "timeout",
                "window": window,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse request timed out",
        )
    except httpx.HTTPStatusError as e:
        logger.error(
            "Langfuse metrics: HTTP error",
            extra={
                "event": "admin_langfuse_metrics",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "http_error",
                "status_code": e.response.status_code,
                "error_message": str(e),
                "window": window,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse API error",
        )
    except httpx.RequestError as e:
        logger.error(
            "Langfuse metrics: request failed",
            extra={
                "event": "admin_langfuse_metrics",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "request_error",
                "error_message": str(e),
                "window": window,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse unreachable",
        )


# ---------------------------------------------------------------------------
# Sessions & Messages
# ---------------------------------------------------------------------------


@router.get("/users/{user_id}/sessions", response_model=AdminSessionListResponse)
def list_sessions_for_user(
    user_id: str,
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return a paginated list of all sessions for a specific user.

    Joins chat_sessions with users to include user_email.
    Aggregates message_count and total_tokens per session.
    """
    # Build base query joining sessions and messages
    sessions_query = (
        db.query(
            ChatSession.id,
            ChatSession.user_id,
            User.email.label("user_email"),
            ChatSession.title,
            func.count(ChatMessage.id).label("message_count"),
            func.coalesce(func.sum(ChatMessage.total_tokens), 0).label("total_tokens"),
            ChatSession.created_at,
            ChatSession.updated_at,
        )
        .join(User, ChatSession.user_id == User.id)
        .outerjoin(ChatMessage, ChatSession.id == ChatMessage.session_id)
        .filter(ChatSession.user_id == user_id)
        .group_by(ChatSession.id, User.email)
        .order_by(ChatSession.updated_at.desc())
    )

    total = sessions_query.count()
    rows = sessions_query.offset(skip).limit(limit).all()

    logger.info(
        "Admin listed sessions for user",
        extra={
            "event": "admin_list_sessions",
            "user_id": current_user.id,
            "target_user_id": user_id,
            "action": "list_sessions",
            "total": total,
            "skip": skip,
            "limit": limit,
        },
    )

    return AdminSessionListResponse(
        items=[
            AdminSessionListItem(
                id=row.id,
                user_id=row.user_id,
                user_email=row.user_email,
                title=row.title,
                message_count=row.message_count,
                total_tokens=row.total_tokens,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/sessions", response_model=AdminSessionListResponse)
def list_all_sessions(
    skip: int = 0,
    limit: int = 20,
    search: Optional[str] = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return paginated chat sessions for all users (newest activity first).

    Optional search matches session title, owner email, or session id substring.
    """
    sessions_query = (
        db.query(
            ChatSession.id,
            ChatSession.user_id,
            User.email.label("user_email"),
            ChatSession.title,
            func.count(ChatMessage.id).label("message_count"),
            func.coalesce(func.sum(ChatMessage.total_tokens), 0).label("total_tokens"),
            ChatSession.created_at,
            ChatSession.updated_at,
        )
        .join(User, ChatSession.user_id == User.id)
        .outerjoin(ChatMessage, ChatSession.id == ChatMessage.session_id)
    )
    q = search.strip() if search else ""
    if q:
        pat = f"%{q}%"
        sessions_query = sessions_query.filter(
            or_(
                ChatSession.title.ilike(pat),
                User.email.ilike(pat),
                ChatSession.id.ilike(pat),
            )
        )
    sessions_query = (
        sessions_query.group_by(ChatSession.id, User.email)
        .order_by(ChatSession.updated_at.desc())
    )

    total = sessions_query.count()
    rows = sessions_query.offset(skip).limit(limit).all()

    logger.info(
        "Admin listed all sessions",
        extra={
            "event": "admin_list_all_sessions",
            "user_id": current_user.id,
            "total": total,
            "skip": skip,
            "limit": limit,
            "search": q or None,
        },
    )

    return AdminSessionListResponse(
        items=[
            AdminSessionListItem(
                id=row.id,
                user_id=row.user_id,
                user_email=row.user_email,
                title=row.title,
                message_count=row.message_count,
                total_tokens=row.total_tokens,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/sessions/{session_id}", response_model=AdminSessionDetail)
def get_session_detail(
    session_id: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return full detail for a specific session including message count and token sum."""
    row = (
        db.query(
            ChatSession.id,
            ChatSession.user_id,
            User.email.label("user_email"),
            ChatSession.title,
            func.count(ChatMessage.id).label("message_count"),
            func.coalesce(func.sum(ChatMessage.total_tokens), 0).label("total_tokens"),
            ChatSession.created_at,
            ChatSession.updated_at,
        )
        .join(User, ChatSession.user_id == User.id)
        .outerjoin(ChatMessage, ChatSession.id == ChatMessage.session_id)
        .filter(ChatSession.id == session_id)
        .group_by(ChatSession.id, User.email)
        .first()
    )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    logger.info(
        "Admin get session detail",
        extra={
            "event": "admin_get_session",
            "user_id": current_user.id,
            "session_id": session_id,
            "action": "get_session_detail",
        },
    )

    return AdminSessionDetail(
        id=row.id,
        user_id=row.user_id,
        user_email=row.user_email,
        title=row.title,
        message_count=row.message_count,
        total_tokens=row.total_tokens,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("/sessions/{session_id}/messages", response_model=list[MessageResponse])
def get_session_messages(
    session_id: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return the full message thread for a session, oldest-first (chat order)."""
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )

    logger.info(
        "Admin get session messages",
        extra={
            "event": "admin_get_messages",
            "user_id": current_user.id,
            "session_id": session_id,
            "action": "get_messages",
            "message_count": len(messages),
        },
    )

    return [MessageResponse.model_validate(m) for m in messages]


# ---------------------------------------------------------------------------
# Feedback & Logs Viewer
# ---------------------------------------------------------------------------


LOG_FILE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".logs", "app.jsonl")


@router.get("/feedback", response_model=AdminFeedbackResponse)
def list_feedback(
    skip: int = 0,
    limit: int = 50,
    feedback_value: Optional[int] = None,
    search: Optional[str] = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return paginated list of chat messages that have feedback, with session and user context.

    Filters by feedback_value (1=up, -1=down) and/or a content substring search.
    """
    # Build base query: only messages with feedback
    query = (
        db.query(ChatMessage)
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .join(User, ChatSession.user_id == User.id)
        .filter(ChatMessage.feedback.isnot(None))
    )

    if feedback_value is not None:
        query = query.filter(ChatMessage.feedback == feedback_value)

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                ChatMessage.content.ilike(pattern),
                ChatMessage.feedback_text.ilike(pattern),
            )
        )

    total = query.count()
    messages = (
        query.order_by(ChatMessage.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    logger.info(
        "Admin listed feedback",
        extra={
            "event": "admin_feedback_list",
            "user_id": current_user.id,
            "skip": skip,
            "limit": limit,
            "feedback_value": feedback_value,
            "search": search,
            "total": total,
        },
    )

    return AdminFeedbackResponse(
        items=[
            AdminFeedbackEntry(
                message_id=m.id,
                session_id=m.session_id,
                user_id=m.session.user_id,
                user_email=m.session.user.email,
                role=m.role,
                content=m.content,
                feedback=m.feedback,
                feedback_text=m.feedback_text,
                created_at=m.created_at,
            )
            for m in messages
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/logs", response_model=AdminLogsResponse)
def list_logs(
    skip: int = 0,
    limit: int = 50,
    level: Optional[str] = None,
    request_id: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(require_admin),
):
    """Return paginated, filtered view of .logs/app.jsonl.

    Reads the JSONL file and filters in-memory: by log level (case-insensitive),
    by request_id (exact match), and/or by a substring in the message.
    Returns 503 if the log file is unreadable.
    """
    log_path = LOG_FILE_PATH

    try:
        with open(log_path, "r", encoding="utf-8") as f:
            raw_lines = f.readlines()
    except OSError:
        logger.error(
            "Admin log viewer: unable to read log file",
            extra={
                "event": "admin_logs_file_error",
                "user_id": current_user.id,
                "path": log_path,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Logs temporarily unavailable",
        )

    # Parse and filter
    filtered: list[dict] = []
    for raw_line in raw_lines:
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            entry = __import__("json").loads(raw_line)
        except Exception:
            continue

        if level is not None:
            entry_level = str(entry.get("level", "")).lower()
            if entry_level != level.lower():
                continue

        if request_id is not None:
            if str(entry.get("request_id", "")) != request_id:
                continue

        if search is not None:
            message = str(entry.get("message", "")).lower()
            if search.lower() not in message:
                continue

        filtered.append(entry)

    total = len(filtered)
    page = filtered[skip : skip + limit]

    logger.info(
        "Admin listed logs",
        extra={
            "event": "admin_logs_list",
            "user_id": current_user.id,
            "skip": skip,
            "limit": limit,
            "level_filter": level,
            "request_id_filter": request_id,
            "search_filter": search,
            "total_matched": total,
        },
    )

    return AdminLogsResponse(
        entries=[AdminLogEntry.model_validate(e) for e in page],
        total=total,
        skip=skip,
        limit=limit,
        level_filter=level,
        search_filter=search,
    )


# ---------------------------------------------------------------------------
# Data Pipeline
# ---------------------------------------------------------------------------

# Maximum collections to fetch stats for (prevents N+1 latency explosion)
MAX_COLLECTION_STATS = int(os.getenv("QDRANT_MAX_COLLECTION_STATS", "50"))
# Concurrency limit to prevent socket exhaustion when fetching stats
PIPELINE_CONCURRENCY_LIMIT = int(os.getenv("PIPELINE_CONCURRENCY_LIMIT", "10"))


def _qdrant_base_url() -> str:
    """Return the normalized Qdrant HTTP base URL."""
    return QDRANT_BASE_URL


async def _fetch_single_collection(
    client: httpx.AsyncClient, base_url: str, name: str, semaphore: asyncio.Semaphore
) -> QdrantCollectionInfo:
    """Fetch stats for a single Qdrant collection with concurrency control.

    Uses a semaphore to limit concurrent requests, preventing socket exhaustion
    when Qdrant is under load or network is slow.
    """
    async with semaphore:
        try:
            col_resp = await client.get(f"{base_url}/collections/{name}")
            col_resp.raise_for_status()
            result = col_resp.json().get("result", {})
            status_raw = result.get("status", "unknown")

            # Map Qdrant status to our status values
            if status_raw == "green":
                status_mapped = "up"
            elif status_raw == "yellow":
                status_mapped = "partial"
            else:
                status_mapped = "down"

            points_count = result.get("points_count", 0)
            vectors_count = result.get("vectors_count", 0)
            vector_size = (
                result.get("config", {})
                .get("params", {})
                .get("vectors", {})
                .get("size", 0)
            )

            return QdrantCollectionInfo(
                name=name,
                points_count=points_count,
                vectors_count=vectors_count,
                vector_size=vector_size,
                status=status_mapped,
            )
        except httpx.RequestError:
            # Individual collection fetch failed — include placeholder
            return QdrantCollectionInfo(
                name=name,
                points_count=0,
                vectors_count=0,
                vector_size=0,
                status="down",
            )


@router.get("/pipeline", response_model=DataPipelineStatus)
async def get_data_pipeline_status(
    current_user: User = Depends(require_admin),
):
    """Return Qdrant collection stats for the admin data pipeline panel."""
    now = datetime.now(timezone.utc)
    qdrant_base_url = _qdrant_base_url()

    if not qdrant_base_url:
        logger.info(
            "Qdrant host not configured",
            extra={
                "event": "data_pipeline_probe",
                "qdrant_status": "unknown",
                "collection_count": 0,
            },
        )
        return DataPipelineStatus(
            qdrant_status="unknown",
            collections=[],
            last_sync=now.isoformat(),
        )

    try:
        headers = {}
        if QDRANT_API_KEY:
            headers["api-key"] = QDRANT_API_KEY
        async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
            # List collections
            resp = await client.get(f"{qdrant_base_url}/collections")
            resp.raise_for_status()
            collection_names = [
                c["name"] for c in resp.json().get("result", {}).get("collections", [])
            ]

            # Limit collections to prevent unbounded latency
            collection_names = collection_names[:MAX_COLLECTION_STATS]

            # Semaphore limits concurrent requests to prevent socket exhaustion
            semaphore = asyncio.Semaphore(PIPELINE_CONCURRENCY_LIMIT)

            # Fetch all collection stats in parallel using asyncio.gather
            collections = await asyncio.gather(
                *[
                    _fetch_single_collection(client, qdrant_base_url, name, semaphore)
                    for name in collection_names
                ]
            )

        logger.info(
            "Data pipeline probe successful",
            extra={
                "event": "data_pipeline_probe",
                "qdrant_status": "up",
                "collection_count": len(collections),
            },
        )

        return DataPipelineStatus(
            qdrant_status="up",
            collections=list(collections),
            last_sync=now.isoformat(),
        )

    except httpx.HTTPError as e:
        logger.warning(
            "Qdrant unreachable",
            extra={
                "event": "data_pipeline_probe",
                "qdrant_status": "down",
                "collection_count": 0,
                "error_type": type(e).__name__,
                "error_message": str(e),
                "qdrant_url": qdrant_base_url,
            },
        )
        return DataPipelineStatus(
            qdrant_status="down",
            collections=[],
            last_sync=now.isoformat(),
        )
