"""
Performance Monitor for GraphRAG System

Monitors and tracks performance metrics for the GraphRAG retrieval system,
including query performance, cache hit rates, resource utilization, and
system responsiveness.
"""
import time
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging
import statistics
from dataclasses import dataclass
from contextlib import contextmanager
import json


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class QueryPerformanceMetrics:
    """Data class for query performance metrics"""
    query_id: str
    query_text: str
    execution_time: float
    vector_search_time: float
    graph_search_time: float
    fusion_time: float
    rerank_time: Optional[float] = None
    cache_hit: bool = False
    results_count: int = 0
    vector_results_count: int = 0
    graph_results_count: int = 0
    fused_results_count: int = 0
    error_occurred: bool = False
    error_message: Optional[str] = None
    timestamp: datetime = None
    step_timings: Dict[str, List[float]] = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()
        if self.step_timings is None:
            self.step_timings = {}


class PerformanceMonitor:
    """
    Monitors performance metrics for GraphRAG system
    """
    def __init__(self, 
                 max_metrics_storage: int = 1000,
                 enable_logging: bool = True,
                 log_level: str = "INFO"):
        
        self.max_metrics_storage = max_metrics_storage
        self.enable_logging = enable_logging
        self.log_level = log_level
        
        # Storage for metrics
        self.query_metrics: List[QueryPerformanceMetrics] = []
        self.current_queries: Dict[str, float] = {}  # query_id -> start_time
        self._step_timings: Dict[str, List[float]] = {}
        
        # Performance thresholds
        self.performance_thresholds = {
            "max_query_time": 5.0,  # seconds
            "max_vector_search_time": 2.0,
            "max_graph_search_time": 3.0,
            "min_cache_hit_rate": 0.3,  # 30%
            "max_error_rate": 0.05  # 5%
        }
        
        if enable_logging:
            logging.getLogger().setLevel(getattr(logging, log_level))
    
    @contextmanager
    def track_query(self, query_text: str, query_id: Optional[str] = None):
        """Context manager to track query performance.

        Usage:
            with monitor.track_query("học phí đại học") as query_tracker:
                # Perform query
                results = await retriever.retrieve_hybrid("học phí đại học")
                query_tracker.results_count = len(results)
        """
        if query_id is None:
            query_id = f"query_{int(time.time() * 1000000)}"

        start_time = time.time()
        self.current_queries[query_id] = start_time

        # Create a query tracker object
        class QueryTracker:
            def __init__(self, monitor, query_id, query_text, start_time):
                self.monitor = monitor
                self.query_id = query_id
                self.query_text = query_text
                self.start_time = start_time
                self.results_count = 0
                self.vector_results_count = 0
                self.graph_results_count = 0
                self.fused_results_count = 0
                self.vector_search_time = 0.0
                self.graph_search_time = 0.0
                self.fusion_time = 0.0
                self.rerank_time = 0.0
                self.cache_hit = False
                self.error_occurred = False
                self.error_message = None

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_val, exc_tb):
                end_time = time.time()
                execution_time = end_time - self.start_time

                # Create metrics record
                metrics = QueryPerformanceMetrics(
                    query_id=self.query_id,
                    query_text=self.query_text,
                    execution_time=execution_time,
                    vector_search_time=self.vector_search_time,
                    graph_search_time=self.graph_search_time,
                    fusion_time=self.fusion_time,
                    rerank_time=self.rerank_time,
                    cache_hit=self.cache_hit,
                    results_count=self.results_count,
                    vector_results_count=self.vector_results_count,
                    graph_results_count=self.graph_results_count,
                    fused_results_count=self.fused_results_count,
                    error_occurred=exc_type is not None,
                    error_message=str(exc_val) if exc_val else None
                )

                # Add to metrics storage
                self.monitor.add_query_metrics(metrics)

                # Remove from current queries
                self.monitor.current_queries.pop(self.query_id, None)

        tracker = QueryTracker(self, query_id, query_text, start_time)
        try:
            yield tracker
        finally:
            # If not already exited through context manager, exit manually
            if query_id in self.current_queries:
                end_time = time.time()
                execution_time = end_time - start_time

                metrics = QueryPerformanceMetrics(
                    query_id=query_id,
                    query_text=query_text,
                    execution_time=execution_time,
                    vector_search_time=0.0,
                    graph_search_time=0.0,
                    fusion_time=0.0,
                    error_occurred=True,
                    error_message="Query interrupted or not properly tracked"
                )

                self.add_query_metrics(metrics)
                self.current_queries.pop(query_id, None)

    def track_query_performance(
        self,
        query_id: str,
        query_text: str,
        execution_start_time: float,
        cache_hit: bool = False,
        vector_results_count: int = 0,
        graph_results_count: int = 0,
        fused_results_count: int = 0,
    ):
        """Track retrieval performance for a specific query.

        This is a convenience method that creates and adds metrics in one call.

        Args:
            query_id: Unique identifier for the query
            query_text: The query text
            execution_start_time: When the query started (timestamp)
            cache_hit: Whether the query was served from cache
            vector_results_count: Number of vector search results
            graph_results_count: Number of graph search results
            fused_results_count: Number of fused results
        """
        execution_time = time.time() - execution_start_time

        metrics = QueryPerformanceMetrics(
            query_id=query_id,
            query_text=query_text,
            execution_time=execution_time,
            vector_search_time=0.0,
            graph_search_time=0.0,
            fusion_time=0.0,
            rerank_time=0.0,
            cache_hit=cache_hit,
            results_count=vector_results_count + graph_results_count,
            vector_results_count=vector_results_count,
            graph_results_count=graph_results_count,
            fused_results_count=fused_results_count,
            error_occurred=False,
            error_message=None,
        )

        self.add_query_metrics(metrics)
        return metrics
    
    def add_query_metrics(self, metrics: QueryPerformanceMetrics):
        """
        Add query metrics to storage and maintain size limits
        
        Args:
            metrics: Query performance metrics to add
        """
        self.query_metrics.append(metrics)
        
        # Maintain storage limit
        if len(self.query_metrics) > self.max_metrics_storage:
            self.query_metrics = self.query_metrics[-self.max_metrics_storage:]
        
        # Log performance if enabled
        if self.enable_logging:
            self._log_query_performance(metrics)
    
    def _log_query_performance(self, metrics: QueryPerformanceMetrics):
        """
        Log query performance metrics
        
        Args:
            metrics: Query performance metrics to log
        """
        if metrics.error_occurred:
            logger.warning(
                f"ERRQ Query[{metrics.query_id[:8]}] - "
                f"Time: {metrics.execution_time:.3f}s, "
                f"Error: {metrics.error_message}"
            )
        else:
            performance_str = (
                f"PERF Query[{metrics.query_id[:8]}] - "
                f"Total: {metrics.execution_time:.3f}s, "
                f"Vec: {metrics.vector_search_time:.3f}s, "
                f"Graph: {metrics.graph_search_time:.3f}s, "
                f"Fusion: {metrics.fusion_time:.3f}s, "
                f"Results: {metrics.results_count}, "
                f"Cache: {'HIT' if metrics.cache_hit else 'MISS'}"
            )
            
            # Log as warning if performance exceeds thresholds
            if metrics.execution_time > self.performance_thresholds["max_query_time"]:
                logger.warning(performance_str)
            else:
                logger.info(performance_str)
    
    def get_current_metrics(self) -> Dict[str, Any]:
        """
        Get current performance metrics
        
        Returns:
            Dictionary with current performance metrics
        """
        if not self.query_metrics:
            return {
                "status": "no_data",
                "timestamp": datetime.now().isoformat(),
                "recent_queries_count": 0
            }
        
        # Calculate various metrics
        recent_metrics = self.query_metrics[-100:] if len(self.query_metrics) > 100 else self.query_metrics
        
        # Time metrics
        execution_times = [m.execution_time for m in recent_metrics]
        vector_times = [m.vector_search_time for m in recent_metrics]
        graph_times = [m.graph_search_time for m in recent_metrics]
        fusion_times = [m.fusion_time for m in recent_metrics]
        
        # Count metrics
        total_queries = len(recent_metrics)
        error_count = sum(1 for m in recent_metrics if m.error_occurred)
        cache_hit_count = sum(1 for m in recent_metrics if m.cache_hit)
        
        # Calculate statistics
        metrics = {
            "timestamp": datetime.now().isoformat(),
            "status": "active",
            "query_statistics": {
                "total_queries": total_queries,
                "successful_queries": total_queries - error_count,
                "error_count": error_count,
                "error_rate": error_count / total_queries if total_queries > 0 else 0,
                "cache_hit_count": cache_hit_count,
                "cache_hit_rate": cache_hit_count / total_queries if total_queries > 0 else 0,
                "current_active_queries": len(self.current_queries)
            },
            "time_statistics": {
                "execution_time": {
                    "avg": statistics.mean(execution_times),
                    "median": statistics.median(execution_times),
                    "min": min(execution_times),
                    "max": max(execution_times),
                    "p95": self._percentile(execution_times, 95),
                    "p99": self._percentile(execution_times, 99)
                },
                "vector_search_time": {
                    "avg": statistics.mean(vector_times),
                    "median": statistics.median(vector_times),
                    "min": min(vector_times),
                    "max": max(vector_times)
                },
                "graph_search_time": {
                    "avg": statistics.mean(graph_times),
                    "median": statistics.median(graph_times),
                    "min": min(graph_times),
                    "max": max(graph_times)
                },
                "fusion_time": {
                    "avg": statistics.mean(fusion_times),
                    "median": statistics.median(fusion_times),
                    "min": min(fusion_times),
                    "max": max(fusion_times)
                }
            },
            "result_statistics": {
                "avg_results_per_query": statistics.mean([m.results_count for m in recent_metrics]) if recent_metrics else 0,
                "avg_vector_results": statistics.mean([m.vector_results_count for m in recent_metrics]) if recent_metrics else 0,
                "avg_graph_results": statistics.mean([m.graph_results_count for m in recent_metrics]) if recent_metrics else 0,
                "avg_fused_results": statistics.mean([m.fused_results_count for m in recent_metrics]) if recent_metrics else 0
            },
            "performance_indicators": {
                "within_threshold": {
                    "avg_query_time": statistics.mean(execution_times) <= self.performance_thresholds["max_query_time"],
                    "error_rate": (error_count / total_queries if total_queries > 0 else 0) <= self.performance_thresholds["max_error_rate"],
                    "cache_hit_rate": (cache_hit_count / total_queries if total_queries > 0 else 0) >= self.performance_thresholds["min_cache_hit_rate"]
                },
                "recommendations": self._generate_recommendations(
                    statistics.mean(execution_times),
                    error_count / total_queries if total_queries > 0 else 0,
                    cache_hit_count / total_queries if total_queries > 0 else 0
                )
            }
        }
        
        return metrics
    
    def _percentile(self, data: List[float], percentile: float) -> float:
        """
        Calculate percentile of data
        
        Args:
            data: List of numeric values
            percentile: Percentile to calculate (0-100)
            
        Returns:
            Calculated percentile value
        """
        if not data:
            return 0.0
        
        sorted_data = sorted(data)
        index = (percentile / 100) * (len(sorted_data) - 1)
        lower_index = int(index)
        upper_index = min(lower_index + 1, len(sorted_data) - 1)
        
        if lower_index == upper_index:
            return sorted_data[lower_index]
        
        # Interpolate between values
        fraction = index - lower_index
        return sorted_data[lower_index] + fraction * (sorted_data[upper_index] - sorted_data[lower_index])
    
    def _generate_recommendations(self, avg_time: float, error_rate: float, cache_hit_rate: float) -> List[str]:
        """
        Generate performance recommendations based on metrics
        
        Args:
            avg_time: Average query time
            error_rate: Error rate
            cache_hit_rate: Cache hit rate
            
        Returns:
            List of recommendations
        """
        recommendations = []
        
        if avg_time > self.performance_thresholds["max_query_time"]:
            recommendations.append("⚠️ Query time exceeding threshold - consider optimizing search algorithms")
        
        if error_rate > self.performance_thresholds["max_error_rate"]:
            recommendations.append("⚠️ Error rate exceeding threshold - investigate system reliability")
        
        if cache_hit_rate < self.performance_thresholds["min_cache_hit_rate"]:
            recommendations.append("💡 Low cache hit rate - consider adjusting TTL or cache strategy")
        
        if not recommendations:
            recommendations.append("✅ Performance indicators within acceptable thresholds")
        
        return recommendations
    
    def get_slow_queries(self, threshold: float = 2.0, limit: int = 10) -> List[QueryPerformanceMetrics]:
        """
        Get queries that exceeded a time threshold
        
        Args:
            threshold: Time threshold in seconds
            limit: Maximum number of results to return
            
        Returns:
            List of slow query metrics
        """
        slow_queries = [
            m for m in self.query_metrics 
            if m.execution_time > threshold and not m.error_occurred
        ]
        
        # Sort by execution time (descending)
        slow_queries.sort(key=lambda x: x.execution_time, reverse=True)
        
        return slow_queries[:limit]
    
    def get_error_queries(self, limit: int = 10) -> List[QueryPerformanceMetrics]:
        """
        Get queries that resulted in errors
        
        Args:
            limit: Maximum number of results to return
            
        Returns:
            List of error query metrics
        """
        error_queries = [m for m in self.query_metrics if m.error_occurred]
        
        # Sort by timestamp (most recent first)
        error_queries.sort(key=lambda x: x.timestamp, reverse=True)
        
        return error_queries[:limit]
    
    def reset_metrics(self):
        """
        Reset all performance metrics
        """
        self.query_metrics.clear()
        self._step_timings.clear()
        logger.info("Performance metrics reset")

    # ── Step-level timing ──────────────────────────────────────────

    @contextmanager
    def track_step(self, step_name: str):
        """Context manager to record per-step timing.

        Usage:
            with monitor.track_step("embedding"):
                embedding = embedder.embed_query(query)
        """
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - start
            if step_name not in self._step_timings:
                self._step_timings[step_name] = []
            self._step_timings[step_name].append(elapsed)

    def get_step_stats(self, step_name: str) -> Dict[str, float]:
        """Return {mean, p50, p95, count} for a named step."""
        values = self._step_timings.get(step_name, [])
        if not values:
            return {"mean": 0.0, "p50": 0.0, "p95": 0.0, "count": 0}

        sorted_vals = sorted(values)
        n = len(sorted_vals)

        def pct(data, p):
            idx = (p / 100.0) * (len(data) - 1)
            lo = int(idx)
            hi = min(lo + 1, len(data) - 1)
            frac = idx - lo
            return data[lo] + frac * (data[hi] - data[lo])

        return {
            "mean": statistics.mean(values),
            "p50": pct(sorted_vals, 50),
            "p95": pct(sorted_vals, 95),
            "count": n,
        }

    def get_bottleneck_report(self) -> Dict[str, Any]:
        """Identify the slowest pipeline step by average time.

        Returns a dict with:
            - bottleneck: name of the slowest step
            - all_steps: {step_name: {mean_ms, p95_ms, count}}
            - recommendation: human-readable suggestion
        """
        if not self._step_timings:
            return {
                "bottleneck": None,
                "all_steps": {},
                "recommendation": "No step data collected yet.",
            }

        all_steps: Dict[str, Dict[str, float]] = {}
        slowest_name = None
        slowest_mean = 0.0

        for name, values in self._step_timings.items():
            stats = self.get_step_stats(name)
            all_steps[name] = {
                "mean_ms": round(stats["mean"] * 1000, 2),
                "p95_ms": round(stats["p95"] * 1000, 2),
                "count": stats["count"],
            }
            if stats["mean"] > slowest_mean:
                slowest_mean = stats["mean"]
                slowest_name = name

        recommendation = (
            f"Optimize '{slowest_name}' — it averages {slowest_mean * 1000:.1f}ms "
            f"and is the current bottleneck."
        )

        return {
            "bottleneck": slowest_name,
            "all_steps": all_steps,
            "recommendation": recommendation,
        }

    def reset(self):
        """Clear all metrics and step timings for a clean benchmark run."""
        self.query_metrics.clear()
        self._step_timings.clear()
        self.current_queries.clear()
        logger.info("Performance monitor fully reset (metrics + step timings)")
    
    def export_metrics(self, filepath: str):
        """
        Export metrics to a JSON file
        
        Args:
            filepath: Path to export metrics to
        """
        metrics_data = []
        for metric in self.query_metrics:
            metric_dict = {
                **vars(metric),
                "timestamp": metric.timestamp.isoformat() if metric.timestamp else None
            }
            metrics_data.append(metric_dict)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(metrics_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Performance metrics exported to {filepath}")


# Global performance monitor instance
_global_performance_monitor = None


def get_global_performance_monitor() -> PerformanceMonitor:
    """
    Get the global performance monitor instance
    
    Returns:
        Global PerformanceMonitor instance
    """
    global _global_performance_monitor
    if _global_performance_monitor is None:
        _global_performance_monitor = PerformanceMonitor()
    return _global_performance_monitor


def track_retrieval_performance(
    query_id: str,
    query_text: str,
    execution_start_time: float,
    cache_hit: bool = False,
    vector_results_count: int = 0,
    graph_results_count: int = 0,
    fused_results_count: int = 0,
    vector_search_time: float = 0.0,
    graph_search_time: float = 0.0,
    fusion_time: float = 0.0,
    rerank_time: float = 0.0,
    error_occurred: bool = False,
    error_message: Optional[str] = None
) -> QueryPerformanceMetrics:
    """
    Track retrieval performance for a specific query
    
    Args:
        query_id: Unique identifier for the query
        query_text: The query text
        execution_start_time: When the query started (timestamp)
        cache_hit: Whether the query was served from cache
        vector_results_count: Number of vector search results
        graph_results_count: Number of graph search results
        fused_results_count: Number of fused results
        vector_search_time: Time taken for vector search
        graph_search_time: Time taken for graph search
        fusion_time: Time taken for result fusion
        rerank_time: Time taken for reranking
        error_occurred: Whether an error occurred
        error_message: Error message if error occurred
        
    Returns:
        QueryPerformanceMetrics object
    """
    monitor = get_global_performance_monitor()
    
    execution_time = time.time() - execution_start_time
    
    metrics = QueryPerformanceMetrics(
        query_id=query_id,
        query_text=query_text,
        execution_time=execution_time,
        vector_search_time=vector_search_time,
        graph_search_time=graph_search_time,
        fusion_time=fusion_time,
        rerank_time=rerank_time,
        cache_hit=cache_hit,
        vector_results_count=vector_results_count,
        graph_results_count=graph_results_count,
        fused_results_count=fused_results_count,
        error_occurred=error_occurred,
        error_message=error_message
    )
    
    monitor.add_query_metrics(metrics)
    
    return metrics


def get_performance_summary() -> Dict[str, Any]:
    """
    Get a summary of the current system performance
    
    Returns:
        Dictionary with performance summary
    """
    monitor = get_global_performance_monitor()
    return monitor.get_current_metrics()


def get_slow_query_report(threshold: float = 1.0) -> Dict[str, Any]:
    """
    Get a report of slow queries
    
    Args:
        threshold: Time threshold for slow queries
        
    Returns:
        Dictionary with slow query report
    """
    monitor = get_global_performance_monitor()
    slow_queries = monitor.get_slow_queries(threshold=threshold)
    
    return {
        "threshold": threshold,
        "total_slow_queries": len(slow_queries),
        "slow_queries": [
            {
                "query_id": sq.query_id,
                "query": sq.query_text[:100] + "..." if len(sq.query_text) > 100 else sq.query_text,
                "execution_time": sq.execution_time,
                "timestamp": sq.timestamp.isoformat() if sq.timestamp else None
            }
            for sq in slow_queries
        ],
        "timestamp": datetime.now().isoformat()
    }


# Example usage and testing
if __name__ == "__main__":
    import asyncio
    
    async def test_performance_monitor():
        """
        Test the performance monitor functionality
        """
        logger.info("Testing Performance Monitor...")
        
        monitor = PerformanceMonitor(max_metrics_storage=50)
        
        # Simulate some queries with different performance characteristics
        for i in range(10):
            query_text = f"Test query {i+1} for performance monitoring"
            query_id = f"test_query_{i+1}"
            
            # Simulate different performance times
            if i % 3 == 0:
                # Slow query simulation
                time.sleep(0.1)  # Simulate processing time
                vector_time = 0.15
                graph_time = 0.25
                fusion_time = 0.1
            else:
                # Normal query simulation
                time.sleep(0.02)  # Simulate processing time
                vector_time = 0.03
                graph_time = 0.04
                fusion_time = 0.02
            
            # Create metrics
            metrics = QueryPerformanceMetrics(
                query_id=query_id,
                query_text=query_text,
                execution_time=vector_time + graph_time + fusion_time,
                vector_search_time=vector_time,
                graph_search_time=graph_time,
                fusion_time=fusion_time,
                results_count=min(10, i + 5),
                cache_hit=(i % 2 == 0),  # Alternate cache hits
                error_occurred=(i == 7)  # Query 7 has an error
            )
            
            if i == 7:
                metrics.error_message = "Simulated error in query processing"
            
            monitor.add_query_metrics(metrics)
        
        # Get current metrics
        current_metrics = monitor.get_current_metrics()
        print("📊 Current Performance Metrics:")
        print(f"   Total queries: {current_metrics['query_statistics']['total_queries']}")
        print(f"   Successful queries: {current_metrics['query_statistics']['successful_queries']}")
        print(f"   Error rate: {current_metrics['query_statistics']['error_rate']:.2%}")
        print(f"   Cache hit rate: {current_metrics['query_statistics']['cache_hit_rate']:.2%}")
        print(f"   Avg execution time: {current_metrics['time_statistics']['execution_time']['avg']:.3f}s")
        print(f"   Avg results per query: {current_metrics['result_statistics']['avg_results_per_query']:.1f}")
        
        # Get slow queries
        slow_report = get_slow_query_report(threshold=0.15)
        print(f"\n🐌 Slow Queries (>{0.15}s): {slow_report['total_slow_queries']}")
        for sq in slow_report['slow_queries']:
            print(f"   - Query {sq['query_id']}: {sq['execution_time']:.3f}s")
        
        # Get error queries
        error_queries = monitor.get_error_queries()
        print(f"\n❌ Error Queries: {len(error_queries)}")
        for eq in error_queries:
            print(f"   - Query {eq.query_id}: {eq.error_message}")
        
        # Test context manager tracking
        print(f"\n🔄 Testing Context Manager Tracking...")
        with monitor.track_query("Context manager test query") as qt:
            # Simulate processing
            time.sleep(0.05)
            qt.results_count = 5
            qt.vector_results_count = 8
            qt.graph_results_count = 6
            qt.fused_results_count = 5
            qt.vector_search_time = 0.02
            qt.graph_search_time = 0.03
            qt.fusion_time = 0.01
            qt.cache_hit = False
        
        print("✅ Performance monitor testing completed!")
    
    # Run the test
    asyncio.run(test_performance_monitor())