"""Langfuse tracing degrades to a no-op when it is not configured."""
import asyncio

import pytest

from src.core import langfuse_tracing as tracing
from src.core.config import LANGFUSE_ENABLED


def test_disabled_without_keys():
    assert LANGFUSE_ENABLED is False
    assert tracing.is_tracing_enabled() is False


def test_helpers_are_noops_when_disabled():
    tracing.init_tracing()
    with tracing.trace_attributes(user_id="u", session_id="s", trace_name="chat"):
        tracing.score_current_span("x", 1.0)
    tracing.shutdown_tracing()
    assert not tracing.get_trace_id()


def test_span_context_propagates_errors():
    async def fail():
        async with tracing.span_context("s", input="q", as_type="chain") as span:
            span.update(output="x")
            raise KeyError("boom")

    with pytest.raises(KeyError):
        asyncio.run(fail())
