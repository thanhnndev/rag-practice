"""Per-stage timing helpers for the retrieval pipeline."""
import time
from typing import Dict, Optional

from src.core.langfuse_tracing import get_current_span

__all__ = ["TracingTimer", "compute_bottleneck", "get_current_span"]


class TracingTimer:
    """Time a block and record the milliseconds in ``timings_dict``.

    Usage:
        with TracingTimer("embedding", timings) as timer:
            embedding = await embedder.embed_query_async(query)
        # timer.ms is available after the block
    """

    def __init__(self, stage_name: str, timings_dict: Optional[dict] = None):
        self.stage_name = stage_name
        self.timings_dict = {} if timings_dict is None else timings_dict
        self.start = 0.0
        self.end = 0.0
        self.ms = 0.0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.end = time.perf_counter()
        self.ms = round((self.end - self.start) * 1000, 2)
        self.timings_dict[self.stage_name] = self.ms


def compute_bottleneck(timings: Dict[str, float]) -> str:
    """Return the slowest stage from a timings dict, or "unknown" if empty."""
    if not timings:
        return "unknown"
    return max(timings, key=timings.get)
