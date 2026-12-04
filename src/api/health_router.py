"""Health, readiness, and liveness endpoints with dependency probes."""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.core.config import MODEL_PRELOAD_REQUIRED, PRELOAD_MODELS, QDRANT_BASE_URL
from src.db.database import engine

logger = logging.getLogger(__name__)

router = APIRouter()

PROBE_TIMEOUT = 1.0
VERSION = "0.1.0"


# ---------------------------------------------------------------------------
# Response schemas (kept local to avoid polluting shared schemas.py)
# ---------------------------------------------------------------------------

class HealthCheck(BaseModel):
    """Status of a single dependency probe."""
    status: str = Field(..., description="up, down, degraded, or unknown")
    detail: Optional[str] = Field(None, description="Optional diagnostic detail")


class HealthResponse(BaseModel):
    """Basic health check response."""
    status: str
    version: str
    checks: dict[str, HealthCheck]


class ReadyResponse(BaseModel):
    """Full readiness response with all dependency probes."""
    status: str = Field(..., description="ok, degraded, or down")
    checks: dict[str, HealthCheck]


# ---------------------------------------------------------------------------
# Probe implementations
# ---------------------------------------------------------------------------

# Dedicated thread pool for health probes — isolated from the default
# executor to prevent saturation under high load or DB connection exhaustion.
# Uses max_workers=2 so a single hanging probe (e.g. TCP timeout) cannot
# block all subsequent probes; the second worker acts as a spare.
_health_probe_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="health-probe")

# Maximum wall-clock seconds to wait for the DB probe before declaring it down.
_DB_PROBE_TIMEOUT = 5.0


async def _probe_database() -> HealthCheck:
    """Check database connectivity via engine.connect().

    Runs in a dedicated thread pool (not the default executor) to avoid
    saturating the event loop's shared pool under high load, which could
    cause false-negative health checks in orchestration systems.
    Includes a timeout so a hanging DB connection does not occupy the
    thread indefinitely and block all subsequent probes.
    """
    import asyncio

    try:
        def _connect():
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))

        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(_health_probe_executor, _connect)
        await asyncio.wait_for(future, timeout=_DB_PROBE_TIMEOUT)
        return HealthCheck(status="up")
    except asyncio.TimeoutError:
        logger.warning("Database probe timed out after %.1fs", _DB_PROBE_TIMEOUT)
        return HealthCheck(status="down", detail=f"Probe timed out after {_DB_PROBE_TIMEOUT}s")
    except OperationalError as exc:
        logger.warning("Database probe failed: %s", exc)
        return HealthCheck(status="down", detail=str(exc))
    except Exception as exc:
        logger.warning("Database probe unexpected error: %s", exc)
        return HealthCheck(status="down", detail=str(exc))


async def _probe_qdrant() -> HealthCheck:
    """Check Qdrant connectivity via the collections endpoint.

    Uses httpx.AsyncClient to avoid blocking the event loop.
    """
    if not QDRANT_BASE_URL:
        return HealthCheck(
            status="unknown",
            detail="QDRANT_HOST not configured",
        )
    url = f"{QDRANT_BASE_URL}/collections"
    try:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT) as client:
            response = await client.get(url)
            if response.status_code == 200:
                return HealthCheck(status="up")
            return HealthCheck(
                status="down",
                detail=f"HTTP {response.status_code}",
            )
    except httpx.TimeoutException:
        return HealthCheck(status="down", detail="Probe timed out")
    except httpx.ConnectError as exc:
        return HealthCheck(status="down", detail=f"Connection refused: {exc}")
    except Exception as exc:
        logger.warning("Qdrant probe unexpected error: %s", exc)
        return HealthCheck(status="down", detail=str(exc))


def _probe_llm() -> HealthCheck:
    """Check LLM availability — no ping endpoint available, report unknown."""
    return HealthCheck(status="unknown", detail="No LLM ping endpoint available")


def _probe_embedding_model(request: Request) -> HealthCheck:
    """Report embedding model readiness without triggering a model load."""
    if not PRELOAD_MODELS:
        return HealthCheck(
            status="degraded",
            detail="Model preload disabled",
        )

    if getattr(request.app.state, "model_ready", False):
        detail = getattr(request.app.state, "model_detail", None)
        return HealthCheck(status="up", detail=detail)

    error = getattr(request.app.state, "model_error", None)
    if error:
        status = "down" if MODEL_PRELOAD_REQUIRED else "degraded"
        return HealthCheck(status=status, detail=error)

    return HealthCheck(status="down", detail="Model preload has not completed")


def _compute_overall_status(checks: dict[str, HealthCheck]) -> str:
    """Derive overall status from individual probe results.

    - "ok" if all probes are "up"
    - "degraded" if any probe is "degraded" or "unknown"
    - "down" if any probe is "down"
    """
    statuses = [c.status for c in checks.values()]
    if any(s == "down" for s in statuses):
        return "down"
    if any(s in ("degraded", "unknown") for s in statuses):
        return "degraded"
    return "ok"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/health")
async def get_health() -> HealthResponse:
    """Basic health check with database connectivity probe."""
    db_check = await _probe_database()
    return HealthResponse(
        status="ok" if db_check.status == "up" else "degraded",
        version=VERSION,
        checks={"database": db_check},
    )


@router.get("/ready")
async def get_ready(request: Request) -> ReadyResponse:
    """Full readiness check probing all dependencies."""
    db_check = await _probe_database()
    qdrant_check = await _probe_qdrant()
    embedding_check = _probe_embedding_model(request)
    llm_check = _probe_llm()

    checks = {
        "database": db_check,
        "qdrant": qdrant_check,
        "embedding_model": embedding_check,
        "llm": llm_check,
    }

    overall = _compute_overall_status(checks)

    return ReadyResponse(status=overall, checks=checks)


@router.get("/live")
def get_live() -> dict:
    """Simple liveness check — confirms process is alive."""
    return {"status": "ok"}
