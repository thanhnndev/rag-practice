"""Centralized Langfuse tracing utilities with per-stage timing support.

Provides:
- TracingTimer: context manager for per-stage timing that auto-injects into Langfuse
- inject_pipeline_metadata: structured metadata injection for the full RAG pipeline
- Safe Langfuse imports with graceful degradation
"""
import time
import logging
from contextlib import contextmanager
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# Langfuse v4 SDK safe imports with graceful degradation
try:
    from langfuse import observe, get_client

    class CurrentSpanProxy:
        def update(self, **kwargs):
            try:
                get_client().update_current_span(**kwargs)
            except Exception:
                pass

    def get_current_span():
        return CurrentSpanProxy()

    _LANGFUSE_AVAILABLE = True
except ImportError:
    def observe(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator

    class DummyClient:
        def update_current_span(self, **kwargs):
            pass

    def get_client():
        return DummyClient()

    def get_current_span():
        return None

    _LANGFUSE_AVAILABLE = False


class TracingTimer:
    """Context manager for per-stage timing that auto-injects into the current Langfuse span.

    Usage:
        with TracingTimer("embedding", span) as timer:
            embedding = await embedder.embed_query_async(query)
        # timer.ms is available after the block
    """

    def __init__(self, stage_name: str, timings_dict: Optional[dict] = None):
        self.stage_name = stage_name
        self.timings_dict = timings_dict or {}
        self.start = 0.0
        self.end = 0.0
        self.ms = 0.0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.end = time.perf_counter()
        self.ms = round((self.end - self.start) * 1000, 2)
        if self.timings_dict is not None:
            self.timings_dict[self.stage_name] = self.ms


@contextmanager
def span_stage_timer(stage_name: str):
    """Yield a timer that auto-injects timing into the current Langfuse span metadata.

    Usage:
        with span_stage_timer("embedding"):
            embedding = await embedder.embed_query_async(query)
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        try:
            span = get_current_span()
            if span is not None:
                span.update(metadata={f"stage_{stage_name}_ms": elapsed_ms})
        except Exception:
            pass


def inject_pipeline_metadata(
    routing_ms: float = 0,
    embed_ms: float = 0,
    qdrant_ms: float = 0,
    neo4j_ms: float = 0,
    fusion_ms: float = 0,
    rerank_ms: float = 0,
    llm_ms: float = 0,
    total_ms: float = 0,
    cache_hit: bool = False,
    search_type: str = "",
    use_graph: bool = False,
    use_rerank: bool = False,
    use_relationships: bool = False,
    vector_hits: int = 0,
    graph_hits: int = 0,
    rerank_hits: int = 0,
    output_count: int = 0,
    intent: str = "",
    confidence: float = 0,
    ambiguity: float = 0,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
):
    """Inject comprehensive pipeline metadata into the current Langfuse span.

    Call this at the end of a request to provide a full breakdown of where
    time was spent, which components were activated, and token usage.
    """
    try:
        span = get_current_span()
        if span is None:
            return
        span.update(metadata={
            # Timing breakdown (ms)
            "timing_routing_ms": routing_ms,
            "timing_embed_ms": embed_ms,
            "timing_qdrant_ms": qdrant_ms,
            "timing_neo4j_ms": neo4j_ms,
            "timing_fusion_ms": fusion_ms,
            "timing_rerank_ms": rerank_ms,
            "timing_llm_ms": llm_ms,
            "timing_total_ms": total_ms,
            # Pipeline decisions
            "cache_hit": cache_hit,
            "search_type": search_type,
            "use_graph": use_graph,
            "use_rerank": use_rerank,
            "use_relationships": use_relationships,
            # Result counts
            "vector_hits": vector_hits,
            "graph_hits": graph_hits,
            "rerank_hits": rerank_hits,
            "output_count": output_count,
            # Routing signals
            "intent": intent,
            "confidence": confidence,
            "ambiguity": ambiguity,
            # Token usage
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        })
    except Exception:
        pass


def compute_bottleneck(timings: Dict[str, float]) -> str:
    """Return the slowest stage from a timings dict.

    Args:
        timings: dict of {stage_name: ms}

    Returns:
        Name of the slowest stage, or "unknown" if empty.
    """
    if not timings:
        return "unknown"
    return max(timings, key=timings.get)
