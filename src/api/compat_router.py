"""Backwards-compatible POST /chat endpoint for legacy clients.

DEPRECATED: This endpoint exists solely for clients that call POST /chat
without authentication. New clients should use /api/chat or /api/chat/stream.

Observability:
- event='compat_endpoint_used' — legacy client hit this endpoint
- event='compat_endpoint_error' — error during agent execution
"""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.core.config import DASHSCOPE_API_KEY
from src.core.limiter import limiter

logger = logging.getLogger(__name__)

router = APIRouter(tags=["compat"])


class CompatChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)


class CompatChatResponse(BaseModel):
    response: str


@router.post("/chat")
@limiter.limit("5/minute")
async def compat_chat(request: Request, body: CompatChatRequest) -> JSONResponse:
    """Backwards-compatible chat endpoint — no auth, rate-limited, deprecated.

    Accepts {"query": "..."} and returns {"response": "..."}.
    Always includes X-Deprecated header directing clients to migrate.
    """
    logger.info(
        "Compat endpoint called",
        extra={"event": "compat_endpoint_used"},
    )

    # Check API key availability before attempting agent call
    if not DASHSCOPE_API_KEY:
        return JSONResponse(
            status_code=502,
            headers={"X-Deprecated": "Use /api/chat or /api/chat/stream instead"},
            content={
                "detail": "AI service unavailable: DASHSCOPE_API_KEY not configured"
            },
        )

    # Deferred import to avoid loading src.tools (which requires API keys) at module level
    try:
        from src.agent.agent import create_agent, run_agent_loop

        client = create_agent()
        response_text = run_agent_loop(client=client, user_input=body.query)
    except Exception as e:
        logger.error(
            "Compat endpoint agent loop failed",
            extra={
                "event": "compat_endpoint_error",
                "error_type": type(e).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            headers={"X-Deprecated": "Use /api/chat or /api/chat/stream instead"},
            content={"detail": "Chat processing failed"},
        )

    return JSONResponse(
        status_code=200,
        headers={"X-Deprecated": "Use /api/chat or /api/chat/stream instead"},
        content={"response": response_text},
    )
