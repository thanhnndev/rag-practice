"""
Centralized Langfuse tracing utilities with graceful degradation.

Replaces duplicate try/except Langfuse import blocks scattered across 6 files.
Provides:
  - span_context() — async context manager for nested spans
  - sync_span_context() — sync context manager for non-async code
  - get_trace_id() — get current trace ID
  - score_trace() / score_current_span() — log evaluation scores
  - observe_span() — decorator wrapper
  - Legacy helpers: get_current_span(), inject_retrieval_metadata()

All functions are no-ops when LANGFUSE_ENABLED=false or langfuse not installed.
"""

import logging
import time
from contextlib import asynccontextmanager, contextmanager
from typing import Any, AsyncGenerator, Generator, Optional

from src.core.config import LANGFUSE_ENABLED

logger = logging.getLogger(__name__)


class _DummySpan:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    def update(self, **kwargs):
        pass

    def end(self):
        pass

    def score(self, *args, **kwargs):
        pass

    def score_trace(self, *args, **kwargs):
        pass

    @property
    def trace_id(self):
        return None

# ---------------------------------------------------------------------------
# Langfuse SDK imports with graceful degradation
# ---------------------------------------------------------------------------

try:
    from langfuse import get_client, observe, propagate_attributes

    _SDK_AVAILABLE = True
except ImportError:
    _SDK_AVAILABLE = False

    def observe(*args, **kwargs):
        """No-op decorator when langfuse is not installed."""
        def decorator(fn):
            return fn
        return decorator

    class _DummyClient:
        def start_as_current_observation(self, *args, **kwargs):
            return _DummySpan()

        def get_current_trace_id(self):
            return None

        def update_current_span(self, **kwargs):
            pass

        def score_current_trace(self, *args, **kwargs):
            pass

        def score_current_span(self, *args, **kwargs):
            pass

        def flush(self):
            pass

    def propagate_attributes(**kwargs):
        class _DummyPropagate:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        return _DummyPropagate()

    def get_client():
        return _DummyClient()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def is_tracing_enabled() -> bool:
    """Check if Langfuse tracing is active."""
    return LANGFUSE_ENABLED and _SDK_AVAILABLE


def get_trace_id() -> Optional[str]:
    """Get the current trace ID, or None if not in a trace context."""
    if not is_tracing_enabled():
        return None
    try:
        return get_client().get_current_trace_id()
    except Exception:
        return None


def score_trace(name: str, value: float, data_type: str = "NUMERIC", comment: str = None) -> bool:
    """Log an evaluation score to the current trace.

    Returns True if score was logged, False if tracing unavailable.
    """
    if not is_tracing_enabled():
        return False
    try:
        kwargs: dict[str, Any] = {"name": name, "value": value, "data_type": data_type}
        if comment:
            kwargs["comment"] = comment
        get_client().score_current_trace(**kwargs)
        return True
    except Exception as e:
        logger.debug(f"Failed to score trace: {e}")
        return False


def score_current_span(name: str, value: float, data_type: str = "NUMERIC", comment: str = None) -> bool:
    """Log an evaluation score to the current span.

    Returns True if score was logged, False if tracing unavailable.
    """
    if not is_tracing_enabled():
        return False
    try:
        kwargs: dict[str, Any] = {"name": name, "value": value, "data_type": data_type}
        if comment:
            kwargs["comment"] = comment
        get_client().score_current_span(**kwargs)
        return True
    except Exception as e:
        logger.debug(f"Failed to score span: {e}")
        return False


@asynccontextmanager
async def span_context(
    name: str,
    input: Any = None,
    output: Any = None,
    as_type: str = "span",
    model: str = None,
    metadata: dict = None,
    user_id: str = None,
    session_id: str = None,
    tags: list = None,
) -> AsyncGenerator:
    """Async context manager for creating nested Langfuse spans.

    Usage:
        async with span_context("embedding", input={"query": q}) as span:
            result = await embedder.embed_query_async(q)
            span.update(output={"dim": len(result)})

    Spans auto-nest via OTEL context propagation.
    """
    if not is_tracing_enabled():
        yield _DummySpan()
        return

    try:
        client = get_client()
        kwargs: dict[str, Any] = {"as_type": as_type, "name": name}
        if input is not None:
            kwargs["input"] = input
        if output is not None:
            kwargs["output"] = output
        if model is not None:
            kwargs["model"] = model
        if metadata is not None:
            kwargs["metadata"] = metadata
        if user_id is not None:
            kwargs["user_id"] = user_id
        if session_id is not None:
            kwargs["session_id"] = session_id
        if tags is not None:
            kwargs["tags"] = tags

        with client.start_as_current_observation(**kwargs) as span:
            yield span
    except Exception as e:
        logger.debug(f"span_context error ({name}): {e}")
        yield _DummySpan()


@contextmanager
def sync_span_context(
    name: str,
    input: Any = None,
    output: Any = None,
    as_type: str = "span",
    model: str = None,
    metadata: dict = None,
) -> Generator:
    """Sync context manager for creating nested Langfuse spans.

    Usage:
        with sync_span_context("cache_lookup", input={"query": q}) as span:
            result = cache.get(q)
            span.update(output={"hit": result is not None})
    """
    if not is_tracing_enabled():
        yield _DummySpan()
        return

    try:
        client = get_client()
        kwargs: dict[str, Any] = {"as_type": as_type, "name": name}
        if input is not None:
            kwargs["input"] = input
        if output is not None:
            kwargs["output"] = output
        if model is not None:
            kwargs["model"] = model
        if metadata is not None:
            kwargs["metadata"] = metadata

        with client.start_as_current_observation(**kwargs) as span:
            yield span
    except Exception as e:
        logger.debug(f"sync_span_context error ({name}): {e}")
        yield _DummySpan()


def observe_span(name: str, as_type: str = "span"):
    """Decorator that wraps a function in a Langfuse span.

    Usage:
        @observe_span("my_function", as_type="tool")
        async def my_function(query: str):
            ...
    """
    return observe(name=name, as_type=as_type)


# ---------------------------------------------------------------------------
# Backward compatibility — legacy helpers used by existing code
# ---------------------------------------------------------------------------


class CurrentSpanProxy:
    """Proxy for get_client().update_current_span() — backward compat."""

    def update(self, **kwargs):
        if not is_tracing_enabled():
            return
        try:
            get_client().update_current_span(**kwargs)
        except Exception:
            pass


def get_current_span() -> CurrentSpanProxy:
    """Legacy helper — returns a proxy for span.update() calls."""
    return CurrentSpanProxy()


def inject_retrieval_metadata(response, start_time, search_type=None):
    """Legacy helper — inject retrieval metadata into current span."""
    if not is_tracing_enabled():
        return
    try:
        span = get_current_span()
        if span is not None:
            span.update(metadata={
                "result_count": getattr(response, "total_results", 0),
                "search_type": search_type or getattr(response, "search_type", "unknown"),
                "latency_ms": round((time.time() - start_time) * 1000, 2),
            })
    except Exception:
        pass
