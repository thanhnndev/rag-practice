"""Rate limiting exempt marker for admin endpoints.

Provides a no-argument callable that SlowAPI's ``exempt_when`` parameter
can use to skip rate limiting. Decodes the JWT Authorization header via
a contextvar set by the ``jwt_admin_context_middleware`` FastAPI middleware.

Note: SlowAPI calls ``exempt_when()`` with **no arguments**, so any
callable passed here must not expect a request parameter. We use a
``ContextVar`` to propagate admin status from middleware into this scope.
"""
import time
import uuid
from contextvars import ContextVar
from typing import Optional

from jose import jwt, JWTError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.core.config import JWT_SECRET_KEY, JWT_ALGORITHM
from src.core.logging import request_id_var, user_id_var, get_logger
from src.core.audit import write_audit_log

logger = get_logger(component="middleware")

# Propagated by jwt_admin_context_middleware before rate-limiting runs.
_admin_exempt: ContextVar[bool] = ContextVar("_admin_exempt", default=False)


def get_admin_exempt_var() -> ContextVar[bool]:
    """Return the ContextVar holding admin exemption status.

    Exposed so tests can reset it between requests.
    """
    return _admin_exempt


def set_admin_exempt(value: bool) -> None:
    """Set the admin exemption ContextVar directly.

    Useful in tests that bypass the middleware.
    """
    _admin_exempt.set(value)


def decode_jwt_role(token: str) -> Optional[str]:
    """Decode a JWT and return the role claim, or None on failure.

    No DB lookup — purely extracts claims from the token. Returns None
    for missing, expired, or malformed tokens so callers default to
    non-exempt (rate-limited) behavior.
    """
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload.get("role")
    except (JWTError, Exception):
        return None


def is_admin_exempt() -> bool:
    """Check whether the current request should be exempt from rate limiting.

    Returns True if the JWT role claim is 'admin', False otherwise.
    The contextvar must be set by jwt_admin_context_middleware before
    SlowAPI's rate limiter evaluates the request.
    """
    return _admin_exempt.get()


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Generate a unique X-Request-ID for every request.

    Sets the request_id in both the response header and the structlog
    contextvars so that all log entries within this request carry the
    same identifier.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip for streaming routes to prevent BaseHTTPMiddleware buffering
        if request.url.path == "/api/chat/stream":
            return await call_next(request)

        # Generate or propagate request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))


        # Bind to contextvars so structlog picks it up
        request_id_var.set(request_id)

        # Also store on request.state for downstream access
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id

        return response


class AuditMiddleware(BaseHTTPMiddleware):
    """Capture request/response metadata and write an audit log entry.

    Placed outermost in the middleware stack so it sees the final response
    status code and total duration. Skips audit logging for static file
    responses (SPA fallback) to avoid noise.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip audit for streaming routes to prevent BaseHTTPMiddleware buffering
        if request.url.path == "/api/chat/stream":
            return await call_next(request)

        start_time = time.monotonic()
        response = await call_next(request)


        # Read user_id AFTER call_next — the auth dependency (which sets
        # request.state.user_id) runs inside call_next, not before it.
        # Reading before call_next would always return None.
        user_id = getattr(request.state, "user_id", None)
        if user_id is not None:
            user_id_var.set(str(user_id))

        duration_ms = (time.monotonic() - start_time) * 1000

        # Skip audit for static SPA fallback (not a meaningful API call)
        if request.url.path == "/" and response.status_code == 200:
            return response

        # Get request_id from request.state (set by RequestIDMiddleware)
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

        # Get client IP
        forwarded_for = request.headers.get("X-Forwarded-For")
        client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else request.client.host if request.client else None

        # Write audit log in a fire-and-forget manner
        try:
            write_audit_log(
                user_id=user_id,
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
                ip=client_ip,
            )
        except Exception:
            logger.error("audit_middleware_write_failed", request_id=request_id)

        return response
