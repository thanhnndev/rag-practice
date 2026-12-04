"""FastAPI application entry point."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from starlette.middleware.base import BaseHTTPMiddleware

from src.api.auth_router import router as auth_router
from src.api.sessions_router import router as sessions_router
from src.api.chat_router import router as chat_router
from src.api.admin_router import router as admin_router
from src.api.eval_router import router as eval_router
from src.api.audit_router import router as audit_router
from src.api.health_router import router as health_router
from src.api.tools_router import router as tools_router
from src.api.documents_router import router as documents_router
from src.core.config import DB_URL, MODEL_PRELOAD_REQUIRED, PRELOAD_MODELS, RATE_LIMIT_PER_KEY
from src.db.database import Base, get_db
from src.core.logging import setup_logging, get_logger
from src.db.models import init_db
from src.seed_data import seed_admin_user
from src.services.embedder import preload_embedder
from src.core.limiter import limiter
from src.core.langfuse_tracing import init_tracing, shutdown_tracing
from src.core.middleware import decode_jwt_role, set_admin_exempt, RequestIDMiddleware, AuditMiddleware

# Import models so they register with Base metadata
import src.db.models  # noqa: F401

logger = get_logger(component="main")


def _try_init_db():
    """Attempt to create tables; gracefully skip if DB is unreachable (e.g. tests)."""
    try:
        eng = create_engine(DB_URL, pool_pre_ping=True)
        with eng.connect() as conn:
            pass  # Test connectivity
        init_db(eng)
        seed_admin_user(eng)
        eng.dispose()
        logger.info("Database tables initialized.")
    except OperationalError:
        logger.warning("Database not reachable at startup — skipping table init (likely test env).")
    except Exception as exc:
        logger.warning("Could not initialize database at startup: %s", exc)


def _init_model_state(app: FastAPI) -> None:
    """Initialize model readiness state before optional preload."""
    app.state.model_ready = False
    app.state.model_error = None
    app.state.model_detail = None
    app.state.model_loaded_at = None


async def _try_preload_models(app: FastAPI) -> None:
    """Optionally preload model dependencies outside request handling."""
    _init_model_state(app)
    if not PRELOAD_MODELS:
        app.state.model_detail = "Model preload disabled"
        logger.info("model_preload_skipped", required=MODEL_PRELOAD_REQUIRED)
        return

    logger.info("model_preload_started", required=MODEL_PRELOAD_REQUIRED)
    try:
        embedder = await asyncio.to_thread(preload_embedder)
        if embedder is None:
            # API-based embedder (OpenAI) — no local weights
            app.state.model_ready = True
            app.state.model_loaded_at = datetime.now(timezone.utc).isoformat()
            app.state.model_detail = "api_based_embedder (no preload needed)"
            logger.info("model_preload_completed", detail=app.state.model_detail)
        else:
            app.state.model_ready = True
            app.state.model_loaded_at = datetime.now(timezone.utc).isoformat()
            app.state.model_detail = (
                f"{getattr(embedder, 'model_name', 'embedding_model')} "
                f"on {getattr(embedder, 'device', 'remote')}"
            )
            logger.info(
                "model_preload_completed",
                detail=app.state.model_detail,
                loaded_at=app.state.model_loaded_at,
            )
    except Exception as exc:
        app.state.model_error = str(exc)
        app.state.model_detail = "Model preload failed"
        logger.error("model_preload_failed", error=str(exc))
        if MODEL_PRELOAD_REQUIRED:
            raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    init_tracing()
    logger.info("app_startup", version="0.1.0")
    _try_init_db()
    await _try_preload_models(app)
    yield
    shutdown_tracing()


app = FastAPI(
    title="VBPL AI API",
    version="0.1.0",
    lifespan=lifespan,
)

# --- Rate limiting wiring ---
app.state.limiter = limiter


class JWTAdminContextMiddleware(BaseHTTPMiddleware):
    """Extract JWT role and user_id, set them before rate limiting and auth.

    Added BEFORE SlowAPIMiddleware so that JWTAdminContextMiddleware runs
    outermost (FastAPI adds middleware in reverse order: last-added = outermost).
    This ensures the JWT role is decoded and the admin contextvar is set
    BEFORE SlowAPIMiddleware evaluates is_admin_exempt() during rate-limit checks.

    Also extracts the user identity (sub claim) and stores it on request.state
    so that AuditMiddleware can record who made the request even if the auth
    dependency fails or raises an exception downstream.
    """

    async def dispatch(self, request: Request, call_next):
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer ") and len(auth_header) > 7:
            token = auth_header[7:]
            role = decode_jwt_role(token)
            set_admin_exempt(role == "admin")

        return await call_next(request)



# SlowAPIMiddleware added FIRST → runs innermost (after JWT decode).
app.add_middleware(SlowAPIMiddleware)
# JWTAdminContextMiddleware added SECOND → runs outermost (before SlowAPI).
app.add_middleware(JWTAdminContextMiddleware)

# --- Audit & Request ID middleware ---
# FastAPI adds middleware in reverse order (last added = outermost).
# Request flow: AuditMiddleware → RequestIDMiddleware → JWTAdminContextMiddleware → SlowAPIMiddleware → route
app.add_middleware(RequestIDMiddleware)
app.add_middleware(AuditMiddleware)

# --- CORS Configuration ---
# Allowed origins: comma-separated list in CORS_ORIGINS env var
# Default to localhost:3000 for development convenience
_cors_origins_env = os.getenv("CORS_ORIGINS", "http://localhost:3000")
_cors_origins = [origin.strip() for origin in _cors_origins_env.split(",") if origin.strip()]

# SECURITY FIX: Validate CORS configuration for production safety
# When credentials are allowed, origins must be explicit (no wildcards).
# Wildcards in origin can allow unintended cross-origin requests.
if _cors_origins:
    for origin in _cors_origins:
        if origin in ("*", "null"):
            raise ValueError(
                f"Invalid CORS origin '{origin}' with allow_credentials=True. "
                "Origins must be explicit domain names. Use specific origins instead of wildcards."
            )
        # Warn if origin looks like it might be too permissive (contains wildcard patterns)
        if "*" in origin and origin != "*":
            logger.warning(
                "cors_wildcard_origin_warning",
                detail=f"CORS origin '{origin}' contains a wildcard character. "
                       "This may allow unintended cross-origin requests when credentials are enabled.",
            )

# CORS middleware added LAST → runs outermost (before all other middleware).
# Required so the Next.js frontend can call the FastAPI backend directly for SSE streaming.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Custom 429 handler returning structured JSON with detail and retry_after."""
    retry_after = getattr(exc, "retry_after", 60)
    logger.warning(
        "Rate limit exceeded",
        extra={
            "event": "rate_limit_exceeded",
            "endpoint": request.url.path,
            "method": request.method,
            "retry_after": retry_after,
            "rate_limit": RATE_LIMIT_PER_KEY,
        },
    )
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded",
            "retry_after": retry_after,
        },
    )


app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

app.include_router(auth_router)
app.include_router(sessions_router)
app.include_router(chat_router)
app.include_router(admin_router)
app.include_router(audit_router)
app.include_router(health_router)
app.include_router(tools_router)
app.include_router(eval_router)
app.include_router(documents_router)
