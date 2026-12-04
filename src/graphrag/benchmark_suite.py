"""
Benchmark Suite for GraphRAG Pipeline Profiling

Provides per-step latency measurement, batch benchmarking, baseline comparison,
and result export for the GraphRAG retrieval pipeline.
"""
import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Any, Optional

from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.config import GraphRAGConfig


@dataclass
class BenchmarkResult:
    """Result of a single benchmark run."""
    query: str
    config_name: str
    embedding_time: float
    vector_search_time: float
    graph_search_time: float
    fusion_time: float
    rerank_time: float
    total_time: float
    cache_hit: bool
    results_count: int
    step_timings: Dict[str, float] = field(default_factory=dict)


@dataclass
class AggregateStats:
    """Aggregate statistics from a batch benchmark run."""
    num_queries: int
    mean_total: float
    p50_total: float
    p95_total: float
    p99_total: float
    cache_hit_rate: float
    step_averages: Dict[str, float]
    step_p95: Dict[str, float]


class BenchmarkSuite:
    """Benchmark suite that profiles the GraphRAG pipeline step-by-step."""

    def __init__(self, retriever: GraphRAGRetriever):
        self.retriever = retriever

    async def run_single_query_benchmark(
        self,
        query: str,
        config: Optional[GraphRAGConfig] = None,
    ) -> BenchmarkResult:
        """Run a single query and measure per-step timing.

        Returns a BenchmarkResult with timing for each pipeline step:
        embedding, vector_search, graph_search, fusion, rerank, total.
        """
        if config is None:
            config = GraphRAGConfig()

        step_timings: Dict[str, float] = {}
        total_start = time.perf_counter()

        # 1. Cache check (not timed as a step — it's pre-pipeline)
        cache_hit = False
        cache_key = None
        if config.use_cache and self.retriever.cache_manager:
            cache_key = self.retriever.cache_manager._generate_cache_key(
                query,
                max(config.qdrant_top_k, config.graph_limit),
                target_date=config.target_date,
                use_vector=config.use_vector,
                use_graph=config.use_graph,
            )
            cached = self.retriever.cache_manager.get(cache_key)
            if cached:
                cache_hit = True
                total_elapsed = time.perf_counter() - total_start
                return BenchmarkResult(
                    query=query,
                    config_name="cached",
                    embedding_time=0,
                    vector_search_time=0,
                    graph_search_time=0,
                    fusion_time=0,
                    rerank_time=0,
                    total_time=total_elapsed,
                    cache_hit=True,
                    results_count=len(cached.get("results", [])),
                    step_timings={"total": total_elapsed},
                )

        # 2. Embedding
        embed_start = time.perf_counter()
        query_embedding = self.retriever.embedder.embed_query(query)
        step_timings["embedding"] = time.perf_counter() - embed_start

        # 3. Parallel vector + graph search
        tasks = []
        use_vector = config.use_vector
        use_graph = config.use_graph

        if use_vector:
            vector_task = self.retriever.qdrant_store.hybrid_search_async(
                vector=query_embedding,
                query_text=query,
                limit=config.qdrant_top_k,
                filters=config.metadata_filter,
            )
        else:
            vector_task = None

        if use_graph:
            graph_task = self.retriever._graph_search_async(
                query,
                limit=config.graph_limit,
                target_date=config.target_date if config.use_temporal else None,
                depth=config.graph_depth,
                with_relations=config.use_relationships,
            )
        else:
            graph_task = None

        active_tasks = [t for t in [vector_task, graph_task] if t is not None]

        search_start = time.perf_counter()
        results_list = await asyncio.gather(*active_tasks, return_exceptions=True)
        search_elapsed = time.perf_counter() - search_start

        # Split search time proportionally (we can't measure each independently
        # when they run in parallel, so we attribute the full parallel time to both)
        if vector_task is not None:
            step_timings["vector_search"] = search_elapsed
        if graph_task is not None:
            step_timings["graph_search"] = search_elapsed

        # Unpack results
        vector_hits = []
        graph_hits = []
        idx = 0
        if vector_task is not None:
            vector_hits = results_list[idx] if idx < len(results_list) else []
            idx += 1
        if graph_task is not None:
            graph_hits = results_list[idx] if idx < len(results_list) else []

        if isinstance(vector_hits, Exception):
            vector_hits = []
        if isinstance(graph_hits, Exception):
            graph_hits = []

        # 4. Fusion
        from src.graphrag.fusion_engine import RetrievalResult
        fusion_start = time.perf_counter()

        vector_results = [
            RetrievalResult(
                id=h.id,
                content=h.payload.get("content", ""),
                metadata=h.payload,
                score=h.score,
                source="vector",
                vector_score=h.score,
            )
            for h in vector_hits
        ]

        if vector_results and graph_hits:
            fused_results = self.retriever.fusion_engine.rrf_fusion(
                vector_results,
                graph_hits,
                limit=len(vector_results) + len(graph_hits),
                vector_weight=config.vector_weight,
                graph_weight=config.graph_weight,
            )
        elif vector_results:
            fused_results = vector_results
        elif graph_hits:
            fused_results = list(graph_hits)
        else:
            fused_results = []

        fused_results = self.retriever.fusion_engine.deduplicate_results(fused_results)
        step_timings["fusion"] = time.perf_counter() - fusion_start

        # 5. Temporal (if enabled)
        if config.use_temporal and config.target_date and fused_results:
            temporal_start = time.perf_counter()
            fused_results = self.retriever.fusion_engine.temporal_fusion(
                fused_results, target_date=config.target_date
            )
            step_timings["temporal"] = time.perf_counter() - temporal_start

        # 6. Reranking
        rerank_time = 0.0
        if config.use_rerank and self.retriever.reranker and fused_results:
            rerank_start = time.perf_counter()
            rerank_docs = [
                {"content": r.content, "metadata": r.metadata, "id": r.id}
                for r in fused_results
            ]
            try:
                reranked = self.retriever.reranker.rerank(
                    query, rerank_docs, top_n=len(fused_results)
                )
                rerank_map = {d["id"]: d.get("rerank_score", 0) for d in reranked}
                for r in fused_results:
                    if r.id in rerank_map:
                        r.score = rerank_map[r.id]
                fused_results.sort(key=lambda x: x.score, reverse=True)
            except Exception:
                pass
            rerank_time = time.perf_counter() - rerank_start
        step_timings["rerank"] = rerank_time

        total_time = time.perf_counter() - total_start
        step_timings["total"] = total_time

        return BenchmarkResult(
            query=query,
            config_name="hybrid",
            embedding_time=step_timings.get("embedding", 0),
            vector_search_time=step_timings.get("vector_search", 0),
            graph_search_time=step_timings.get("graph_search", 0),
            fusion_time=step_timings.get("fusion", 0),
            rerank_time=step_timings.get("rerank", 0),
            total_time=total_time,
            cache_hit=cache_hit,
            results_count=len(fused_results),
            step_timings=step_timings,
        )

    async def run_batch_benchmark(
        self,
        queries: List[str],
        config_template: Optional[GraphRAGConfig] = None,
    ) -> AggregateStats:
        """Run N queries sequentially and return aggregate stats.

        Returns mean, p50, p95, p99 for total time, plus per-step averages.
        """
        results: List[BenchmarkResult] = []
        for q in queries:
            result = await self.run_single_query_benchmark(q, config_template)
            results.append(result)

        totals = [r.total_time for r in results]
        sorted_totals = sorted(totals)
        n = len(sorted_totals)

        def percentile(data: List[float], p: float) -> float:
            if not data:
                return 0.0
            idx = (p / 100.0) * (len(data) - 1)
            lo = int(idx)
            hi = min(lo + 1, len(data) - 1)
            frac = idx - lo
            return data[lo] + frac * (data[hi] - data[lo])

        # Per-step averages
        step_keys = ["embedding", "vector_search", "graph_search", "fusion", "rerank"]
        step_averages: Dict[str, float] = {}
        step_p95: Dict[str, float] = {}
        for key in step_keys:
            values = [r.step_timings.get(key, 0) for r in results]
            step_averages[key] = sum(values) / len(values) if values else 0
            step_p95[key] = percentile(sorted(values), 95) if values else 0

        cache_hits = sum(1 for r in results if r.cache_hit)

        return AggregateStats(
            num_queries=n,
            mean_total=sum(totals) / n if n else 0,
            p50_total=percentile(sorted_totals, 50),
            p95_total=percentile(sorted_totals, 95),
            p99_total=percentile(sorted_totals, 99),
            cache_hit_rate=cache_hits / n if n else 0,
            step_averages=step_averages,
            step_p95=step_p95,
        )

    @staticmethod
    def compare_baselines(
        baseline: Dict[str, Any],
        optimized: Dict[str, Any],
    ) -> Dict[str, Dict[str, float]]:
        """Compare two benchmark result dicts and report delta per step.

        Returns: {step: {before_ms, after_ms, delta_ms, delta_pct}}
        """
        steps = ["embedding", "vector_search", "graph_search", "fusion", "rerank", "total"]
        delta: Dict[str, Dict[str, float]] = {}

        for step in steps:
            before = baseline.get(step, 0)
            after = optimized.get(step, 0)
            delta_ms = (after - before) * 1000
            delta_pct = ((after - before) / before * 100) if before > 0 else 0
            delta[step] = {
                "before_ms": round(before * 1000, 3),
                "after_ms": round(after * 1000, 3),
                "delta_ms": round(delta_ms, 3),
                "delta_pct": round(delta_pct, 2),
            }

        return delta

    @staticmethod
    def export_results(
        results: Any,
        filepath: str,
    ) -> Path:
        """Export benchmark results to a JSON file."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        if isinstance(results, BenchmarkResult):
            data = {
                "query": results.query,
                "config_name": results.config_name,
                "step_timings": results.step_timings,
                "cache_hit": results.cache_hit,
                "results_count": results.results_count,
                "total_time": results.total_time,
            }
        elif isinstance(results, AggregateStats):
            data = {
                "num_queries": results.num_queries,
                "mean_total": results.mean_total,
                "p50_total": results.p50_total,
                "p95_total": results.p95_total,
                "p99_total": results.p99_total,
                "cache_hit_rate": results.cache_hit_rate,
                "step_averages": results.step_averages,
                "step_p95": results.step_p95,
            }
        elif isinstance(results, dict):
            data = results
        else:
            data = {"error": "Unsupported result type"}

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return path


def run_benchmark(
    queries: List[str],
    config: Optional[GraphRAGConfig] = None,
) -> AggregateStats:
    """Convenience function to run a benchmark from sync context."""
    retriever = GraphRAGRetriever()
    suite = BenchmarkSuite(retriever)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import nest_asyncio
            nest_asyncio.apply()
            return loop.run_until_complete(suite.run_batch_benchmark(queries, config))
        return asyncio.run(suite.run_batch_benchmark(queries, config))
    finally:
        retriever.close()
