"""
Centralized Langfuse (SDK v5) tracing utilities with graceful degradation.

Provides:
  - init_tracing() / shutdown_tracing() — client setup, Pydantic AI instrumentation, flush
  - span_context() — async context manager for nested spans
  - trace_attributes() — attach user/session ids to every span in a block
  - get_trace_id() — get current trace ID
  - score_trace() / score_current_span() — log evaluation scores
  - get_current_span() — proxy that updates the current span

All functions are no-ops when Langfuse is not configured.
"""

import logging
import sys
import time
from contextlib import asynccontextmanager, nullcontext
from typing import Any, AsyncGenerator, Optional

from langfuse import get_client, observe, propagate_attributes
from opentelemetry import context as otel_context

from src.core.config import LANGFUSE_ENABLED

logger = logging.getLogger(__name__)

__all__ = [
    "CurrentSpanProxy",
    "get_current_span",
    "get_trace_id",
    "init_tracing",
    "inject_retrieval_metadata",
    "RequestTrace",
    "is_tracing_enabled",
    "record_generation",
    "observe",
    "score_current_span",
    "score_trace",
    "score_trace_by_id",
    "shutdown_tracing",
    "span_context",
    "trace_attributes",
]


class _DummySpan:
    def update(self, **kwargs):
        pass

    def score(self, *args, **kwargs):
        pass


def is_tracing_enabled() -> bool:
    """Check if Langfuse tracing is active."""
    return LANGFUSE_ENABLED


def init_tracing() -> bool:
    """Initialize Langfuse and instrument every Pydantic AI agent. Safe to call repeatedly."""
    if not is_tracing_enabled():
        return False
    try:
        from pydantic_ai import Agent

        # get_client() installs the OpenTelemetry tracer provider that Pydantic AI exports to.
        get_client()
        Agent.instrument_all()
        return True
    except Exception as exc:
        logger.warning("Langfuse tracing could not be initialized: %s", exc)
        return False


def shutdown_tracing() -> None:
    """Flush buffered spans before the process exits."""
    if not is_tracing_enabled():
        return
    try:
        get_client().flush()
    except Exception as exc:
        logger.debug("Failed to flush traces: %s", exc)


def get_trace_id() -> Optional[str]:
    """Get the current trace ID, or None if not in a trace context."""
    if not is_tracing_enabled():
        return None
    try:
        return get_client().get_current_trace_id()
    except Exception:
        return None


class RequestTrace:
    """Root observation of one request; every step of the request nests under it.

    The root is not made "current": a streaming response is pulled from several tasks, so
    child spans are attached explicitly through ``context``. Call ``end()`` exactly once.
    """

    def __init__(self, name: str, input: Any = None, user_id: Optional[str] = None,
                 session_id: Optional[str] = None):
        self.output: Any = None
        self.trace_id: Optional[str] = None
        self.context: Optional[dict] = None
        self._span: Any = None
        if not is_tracing_enabled():
            return
        try:
            # Start from an empty context: the web server may have its own span open that is
            # never exported to Langfuse, which would leave the root pointing at a missing parent.
            token = otel_context.attach(otel_context.Context())
            try:
                with trace_attributes(user_id=user_id, session_id=session_id, trace_name=name):
                    self._span = get_client().start_observation(name=name, as_type="chain", input=input)
            finally:
                otel_context.detach(token)
            self.trace_id = self._span.trace_id
            self.context = {"trace_id": self._span.trace_id, "parent_span_id": self._span.id}
        except Exception as exc:
            logger.debug("Failed to start request trace: %s", exc)
            self._span = None

    def end(self) -> None:
        if self._span is None:
            return
        try:
            self._span.update(output=self.output)
            self._span.end()
        except Exception as exc:
            logger.debug("Failed to end request trace: %s", exc)
        self._span = None


def record_generation(**kwargs) -> None:
    """Set model / usage on the current embedding or generation observation."""
    if not is_tracing_enabled():
        return
    try:
        get_client().update_current_generation(**kwargs)
    except Exception as exc:
        logger.debug("Failed to record generation: %s", exc)


def trace_attributes(
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    trace_name: Optional[str] = None,
):
    """Context manager that propagates trace attributes to all spans created inside it."""
    if not is_tracing_enabled():
        return nullcontext()
    return propagate_attributes(
        user_id=str(user_id) if user_id else None,
        session_id=str(session_id) if session_id else None,
        trace_name=trace_name,
    )


def _score(method: str, name: str, value: float, data_type: str, comment: Optional[str]) -> bool:
    if not is_tracing_enabled():
        return False
    try:
        kwargs: dict[str, Any] = {"name": name, "value": value, "data_type": data_type}
        if comment:
            kwargs["comment"] = comment
        getattr(get_client(), method)(**kwargs)
        return True
    except Exception as e:
        logger.debug("Failed to score %s: %s", name, e)
        return False


def score_trace(name: str, value: float, data_type: str = "NUMERIC", comment: str = None) -> bool:
    """Log an evaluation score to the current trace. Returns True if it was logged."""
    return _score("score_current_trace", name, value, data_type, comment)


def score_trace_by_id(trace_id: str, name: str, value: float, comment: Optional[str] = None) -> bool:
    """Score a trace from outside its context, e.g. from a background check."""
    if not is_tracing_enabled() or not trace_id:
        return False
    try:
        get_client().create_score(trace_id=trace_id, name=name, value=value, data_type="NUMERIC",
                                  comment=comment or None)
        return True
    except Exception as e:
        logger.debug("Failed to score %s: %s", name, e)
        return False


def score_current_span(name: str, value: float, data_type: str = "NUMERIC", comment: str = None) -> bool:
    """Log an evaluation score to the current span. Returns True if it was logged."""
    return _score("score_current_span", name, value, data_type, comment)


@asynccontextmanager
async def span_context(
    name: str,
    input: Any = None,
    as_type: str = "span",
    metadata: dict = None,
    trace_context: Optional[dict] = None,
) -> AsyncGenerator:
    """Async context manager for creating nested Langfuse spans.

    Usage:
        async with span_context("embedding", input={"query": q}) as span:
            result = await embedder.embed_query_async(q)
            span.update(output={"dim": len(result)})

    Spans auto-nest via OTEL context propagation. Exceptions from the block propagate.
    """
    manager = None
    span: Any = _DummySpan()
    if is_tracing_enabled():
        try:
            manager = get_client().start_as_current_observation(
                name=name, as_type=as_type, input=input, metadata=metadata,
                **({"trace_context": trace_context} if trace_context else {}),
            )
            span = manager.__enter__()
        except Exception as e:
            logger.debug("span_context error (%s): %s", name, e)
            manager = None
    try:
        yield span
    except BaseException:
        if manager is not None:
            manager.__exit__(*sys.exc_info())
        raise
    else:
        if manager is not None:
            manager.__exit__(None, None, None)


class CurrentSpanProxy:
    """Proxy for get_client().update_current_span()."""

    def update(self, **kwargs):
        if not is_tracing_enabled():
            return
        try:
            get_client().update_current_span(**kwargs)
        except Exception:
            pass


def get_current_span() -> CurrentSpanProxy:
    """Return a proxy for span.update() calls on the current span."""
    return CurrentSpanProxy()


def inject_retrieval_metadata(response, start_time, search_type=None):
    """Attach retrieval result metadata to the current span."""
    if not is_tracing_enabled():
        return
    try:
        get_current_span().update(metadata={
            "result_count": getattr(response, "total_results", 0),
            "search_type": search_type or getattr(response, "search_type", "unknown"),
            "latency_ms": round((time.time() - start_time) * 1000, 2),
        })
    except Exception:
        pass
