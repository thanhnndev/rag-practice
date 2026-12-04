"""Admin audit log query endpoint with pagination and filtering."""
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.core.auth import require_admin
from src.db.database import get_db
from src.db.models import AuditLog, User
from src.db.schemas import AuditLogListResponse, AuditLogResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin-audit"])


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(50, ge=1, le=200, description="Max entries per page"),
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    method: Optional[str] = Query(None, description="Filter by HTTP method"),
    status_code: Optional[int] = Query(None, description="Filter by response status code"),
    path: Optional[str] = Query(None, description="Filter by request path (partial match)"),
    date_from: Optional[datetime] = Query(None, description="Filter from timestamp (inclusive)"),
    date_to: Optional[datetime] = Query(None, description="Filter to timestamp (inclusive)"),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return a paginated, filtered list of audit log entries.

    Requires admin role. Results are ordered by timestamp descending
    (most recent first).
    """
    query = db.query(AuditLog)

    # Apply filters
    if user_id is not None:
        query = query.filter(AuditLog.user_id == user_id)
    if method is not None:
        query = query.filter(AuditLog.method == method.upper())
    if status_code is not None:
        query = query.filter(AuditLog.status_code == status_code)
    if path is not None:
        query = query.filter(AuditLog.path.ilike(f"%{path}%"))
    if date_from is not None:
        query = query.filter(AuditLog.timestamp >= date_from)
    if date_to is not None:
        query = query.filter(AuditLog.timestamp <= date_to)

    # Total count before pagination
    total = query.count()

    # Order by most recent first, paginate
    items = (
        query
        .order_by(AuditLog.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    logger.info(
        "Admin queried audit logs",
        extra={
            "event": "admin_audit_query",
            "admin_user_id": current_user.id,
            "total": total,
            "returned": len(items),
            "skip": skip,
            "limit": limit,
        },
    )

    return AuditLogListResponse(
        items=[AuditLogResponse.model_validate(e) for e in items],
        total=total,
        skip=skip,
        limit=limit,
    )
