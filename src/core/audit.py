"""Audit logging helper — writes audit entries using a dedicated DB session.

Uses its own SessionLocal session (not the dependency-injected one) so that
audit writes succeed even if the main request session rolls back.
"""
from datetime import datetime, timezone
from typing import Optional

from src.db.database import SessionLocal
from src.db.models import AuditLog
from src.core.logging import get_logger

logger = get_logger(component="audit")


def write_audit_log(
    user_id: Optional[str],
    request_id: str,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    ip: Optional[str] = None,
) -> None:
    """Persist an audit log entry using a dedicated database session.

    This function creates its own SessionLocal session to ensure audit
    entries are written even if the main request session is rolled back.

    Args:
        user_id: The authenticated user's ID, or None for unauthenticated.
        request_id: Unique request identifier from X-Request-ID.
        method: HTTP method (GET, POST, etc.).
        path: Request path.
        status_code: Response HTTP status code.
        duration_ms: Request duration in milliseconds.
        ip: Client IP address, or None.
    """
    session = SessionLocal()
    try:
        entry = AuditLog(
            user_id=user_id,
            request_id=request_id,
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
            ip=ip,
            timestamp=datetime.now(timezone.utc),
        )
        session.add(entry)
        session.commit()
        logger.debug(
            "audit_log_written",
            request_id=request_id,
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
        )
    except Exception as exc:
        session.rollback()
        logger.error(
            "audit_log_write_failed",
            request_id=request_id,
            method=method,
            path=path,
            error=str(exc),
            error_type=type(exc).__name__,
        )
    finally:
        session.close()
