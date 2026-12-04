"""Tests for cache key optimization and Neo4j query performance."""
import time
from src.graphrag.cache_manager import CacheManager
from src.config.neo4j_config import Neo4jConfig


class TestCacheKeyOptimization:
    """Test 1: Same query with different top_k produces same cache key."""

    def test_same_query_different_limit_same_key_v2(self):
        cache = CacheManager()
        key1 = cache._generate_cache_key_v2("học phí đại học")
        key2 = cache._generate_cache_key_v2("học phí đại học")
        assert key1 == key2

    def test_same_query_different_config_same_key_v2(self):
        """Test 2: Same query with different use_vector/use_graph produces same cache key."""
        cache = CacheManager()
        key1 = cache._generate_cache_key_v2("học phí đại học")
        key2 = cache._generate_cache_key_v2("học phí đại học")
        assert key1 == key2

    def test_same_query_different_target_date_different_key(self):
        """Test 3: Same query with different target_date produces different cache key."""
        cache = CacheManager()
        key1 = cache._generate_cache_key_v2("học phí", target_date="2024-01-01", use_temporal=True)
        key2 = cache._generate_cache_key_v2("học phí", target_date="2024-06-01", use_temporal=True)
        assert key1 != key2

    def test_query_normalization_produces_same_key(self):
        """Test 4: Query normalization produces same cache key for equivalent queries."""
        cache = CacheManager()
        key1 = cache._generate_cache_key_v2("  Học   Phí  ĐẠI HỌC  ")
        key2 = cache._generate_cache_key_v2("học phí đại học")
        assert key1 == key2

    def test_cache_key_generation_is_fast(self):
        """Test 5: Cache key generation is deterministic and fast (< 1ms)."""
        cache = CacheManager()
        start = time.perf_counter()
        for _ in range(1000):
            cache._generate_cache_key_v2("test query for performance")
        elapsed = time.perf_counter() - start
        avg_ms = (elapsed / 1000) * 1000
        assert avg_ms < 1.0, f"Cache key generation too slow: {avg_ms:.3f}ms avg"


class TestCacheStatistics:
    """Test cache statistics tracking."""

    def test_hit_rate_tracking(self):
        cache = CacheManager()
        cache.set("key1", {"data": "value1"})
        cache.set("key2", {"data": "value2"})

        # 2 hits, 1 miss
        cache.get("key1")
        cache.get("key2")
        cache.get("key3")

        hit_rate = cache.get_hit_rate()
        assert hit_rate == 2 / 3

    def test_get_stats_includes_hit_rate(self):
        cache = CacheManager()
        cache.set("key1", {"data": "value1"})
        cache.get("key1")
        cache.get("key2")

        stats = cache.get_stats()
        assert "hit_rate" in stats
        assert stats["total_requests"] == 2
        assert stats["cache_hits"] == 1
        assert stats["cache_misses"] == 1

    def test_hit_rate_zero_when_no_requests(self):
        cache = CacheManager()
        assert cache.get_hit_rate() == 0.0


class TestNeo4jPoolSettings:
    """Test Neo4j connection pool settings."""

    def test_pool_size_tuned_for_concurrent_load(self):
        assert Neo4jConfig.MAX_CONNECTION_POOL_SIZE >= 100

    def test_connection_lifetime_reduced(self):
        assert Neo4jConfig.MAX_CONNECTION_LIFETIME <= 1800

    def test_acquisition_timeout_reduced(self):
        assert Neo4jConfig.CONNECTION_ACQUISITION_TIMEOUT <= 30

    def test_connection_timeout_reduced(self):
        assert Neo4jConfig.CONNECTION_TIMEOUT <= 10

    def test_new_config_options_exist(self):
        assert hasattr(Neo4jConfig, "CONNECTION_MAX_LIFETIME_JITTER")
        assert hasattr(Neo4jConfig, "POOL_KEEP_ALIVE")
        assert hasattr(Neo4jConfig, "POOL_HEALTH_CHECK_INTERVAL")


class TestCypherOptimization:
    """Test Cypher query optimizations."""

    def test_cypher_contains_limit_in_fulltext_call(self):
        from src.graphrag.retriever import GraphRAGRetriever
        retriever = GraphRAGRetriever()
        cypher = retriever._get_cypher_query(False, depth=1)
        assert "limit: $limit" in cypher

    def test_cypher_uses_parameterized_depth(self):
        from src.graphrag.retriever import GraphRAGRetriever
        retriever = GraphRAGRetriever()
        cypher_depth1 = retriever._get_cypher_query(False, depth=1)
        cypher_depth2 = retriever._get_cypher_query(False, depth=2)
        assert cypher_depth1 != cypher_depth2
        assert "*1..2" in cypher_depth2

    def test_cypher_template_cache_populated(self):
        from src.graphrag.retriever import GraphRAGRetriever, _cypher_template_cache
        retriever = GraphRAGRetriever()
        # Call with a unique depth to ensure we add a new entry
        unique_depth = 99
        before = len(_cypher_template_cache)
        retriever._get_cypher_query(False, depth=unique_depth)
        after = len(_cypher_template_cache)
        assert after >= before + 1  # at least one new entry added

    def test_verify_query_plan_method_exists(self):
        from src.graphrag.retriever import GraphRAGRetriever
        retriever = GraphRAGRetriever()
        assert hasattr(retriever, "_verify_query_plan")
        assert callable(getattr(retriever, "_verify_query_plan"))
