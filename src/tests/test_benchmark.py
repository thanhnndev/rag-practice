"""Tests for the GraphRAG benchmark suite."""
import asyncio
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock

import pytest

from src.graphrag.benchmark_suite import (
    BenchmarkSuite,
    BenchmarkResult,
    AggregateStats,
    run_benchmark,
)
from src.graphrag.config import GraphRAGConfig


def _make_mock_retriever():
    """Create a GraphRAGRetriever mock with all needed sub-mocks."""
    retriever = MagicMock()
    retriever.embedder = MagicMock()
    retriever.embedder.embed_query = MagicMock(return_value=[0.1] * 768)
    retriever.qdrant_store = MagicMock()
    retriever.cache_manager = MagicMock()
    retriever.cache_manager.get = MagicMock(return_value=None)
    retriever.cache_manager._generate_cache_key = MagicMock(return_value="test_key")
    retriever.reranker = MagicMock()
    retriever.reranker.rerank = MagicMock(return_value=[])
    retriever.fusion_engine = MagicMock()
    retriever.fusion_engine.rrf_fusion = MagicMock(return_value=[])
    retriever.fusion_engine.deduplicate_results = MagicMock(return_value=[])
    retriever.fusion_engine.temporal_fusion = MagicMock(return_value=[])
    return retriever


class TestBenchmarkSuiteInit:
    """Test 1: BenchmarkSuite initializes with a GraphRAGRetriever instance."""

    def test_init_with_retriever(self):
        mock_retriever = _make_mock_retriever()
        suite = BenchmarkSuite(mock_retriever)
        assert suite.retriever is mock_retriever


class TestSingleQueryBenchmark:
    """Test 2: run_single_query_benchmark measures per-step timing."""

    def test_single_query_measures_per_step_timing(self):
        mock_retriever = _make_mock_retriever()
        mock_retriever._graph_search_async = AsyncMock(return_value=[])
        mock_retriever.qdrant_store.hybrid_search_async = AsyncMock(return_value=[])

        async def _run():
            suite = BenchmarkSuite(mock_retriever)
            config = GraphRAGConfig(use_vector=True, use_graph=True, use_rerank=False)
            return await suite.run_single_query_benchmark("test query", config)

        result = asyncio.run(_run())

        assert isinstance(result, BenchmarkResult)
        assert result.query == "test query"
        assert result.embedding_time >= 0
        assert result.total_time >= 0
        assert "embedding" in result.step_timings
        assert "total" in result.step_timings
        assert result.cache_hit is False

    def test_cache_hit_returns_early(self):
        mock_retriever = _make_mock_retriever()
        cached_data = {"results": [{"id": "1", "content": "cached"}]}
        mock_retriever.cache_manager.get = MagicMock(return_value=cached_data)

        async def _run():
            suite = BenchmarkSuite(mock_retriever)
            config = GraphRAGConfig(use_cache=True)
            return await suite.run_single_query_benchmark("cached query", config)

        result = asyncio.run(_run())

        assert result.cache_hit is True
        assert result.results_count == 1
        mock_retriever.embedder.embed_query.assert_not_called()


class TestBatchBenchmark:
    """Test 3: run_batch_benchmark returns aggregate stats."""

    def test_batch_returns_aggregate_stats(self):
        mock_retriever = _make_mock_retriever()
        mock_retriever._graph_search_async = AsyncMock(return_value=[])
        mock_retriever.qdrant_store.hybrid_search_async = AsyncMock(return_value=[])

        async def _run():
            suite = BenchmarkSuite(mock_retriever)
            queries = [f"query {i}" for i in range(5)]
            return await suite.run_batch_benchmark(queries)

        stats = asyncio.run(_run())

        assert isinstance(stats, AggregateStats)
        assert stats.num_queries == 5
        assert stats.mean_total >= 0
        assert stats.p50_total >= 0
        assert stats.p95_total >= 0
        assert stats.p99_total >= 0
        assert "embedding" in stats.step_averages
        assert "fusion" in stats.step_averages


class TestCompareBaselines:
    """Test 4: compare_baselines compares two benchmark runs and reports delta."""

    def test_compare_reports_delta_per_step(self):
        baseline = {
            "embedding": 0.100,
            "vector_search": 0.200,
            "graph_search": 0.300,
            "fusion": 0.050,
            "rerank": 0.150,
            "total": 0.800,
        }
        optimized = {
            "embedding": 0.080,
            "vector_search": 0.150,
            "graph_search": 0.250,
            "fusion": 0.040,
            "rerank": 0.100,
            "total": 0.620,
        }

        delta = BenchmarkSuite.compare_baselines(baseline, optimized)

        assert "embedding" in delta
        assert "total" in delta
        assert delta["total"]["before_ms"] == 800.0
        assert delta["total"]["after_ms"] == 620.0
        assert delta["total"]["delta_ms"] < 0
        assert delta["total"]["delta_pct"] < 0

    def test_compare_handles_zero_baseline(self):
        baseline = {"embedding": 0, "total": 0}
        optimized = {"embedding": 0.050, "total": 0.050}

        delta = BenchmarkSuite.compare_baselines(baseline, optimized)

        assert delta["embedding"]["delta_pct"] == 0
        assert delta["embedding"]["delta_ms"] == 50.0


class TestExportResults:
    """Test 5: export_results writes benchmark results to JSON file."""

    def test_export_single_result(self):
        result = BenchmarkResult(
            query="test",
            config_name="hybrid",
            embedding_time=0.1,
            vector_search_time=0.2,
            graph_search_time=0.3,
            fusion_time=0.05,
            rerank_time=0.15,
            total_time=0.8,
            cache_hit=False,
            results_count=10,
        )

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = BenchmarkSuite.export_results(result, f.name)
            assert path.exists()

            with open(path) as fh:
                data = json.load(fh)
            assert data["query"] == "test"
            assert data["total_time"] == 0.8
            Path(path).unlink()

    def test_export_aggregate_stats(self):
        stats = AggregateStats(
            num_queries=10,
            mean_total=0.5,
            p50_total=0.48,
            p95_total=0.7,
            p99_total=0.85,
            cache_hit_rate=0.3,
            step_averages={"embedding": 0.1, "total": 0.5},
            step_p95={"embedding": 0.15, "total": 0.7},
        )

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = BenchmarkSuite.export_results(stats, f.name)
            assert path.exists()

            with open(path) as fh:
                data = json.load(fh)
            assert data["num_queries"] == 10
            assert data["p95_total"] == 0.7
            Path(path).unlink()

    def test_export_dict(self):
        data = {"key": "value", "number": 42}
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = BenchmarkSuite.export_results(data, f.name)
            assert path.exists()

            with open(path) as fh:
                loaded = json.load(fh)
            assert loaded == data
            Path(path).unlink()
