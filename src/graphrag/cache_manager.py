"""
Cache Manager for GraphRAG

Implements multi-tier caching (L1 in-memory, L2 Redis) for GraphRAG retrieval results
with TTL management and performance optimization.
"""
import hashlib
import json
import os
import re
import time
from typing import Any, Optional, Dict, List
from datetime import datetime
import asyncio
import logging
from functools import wraps
from dataclasses import dataclass

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    redis = None

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """Represents a cache entry"""
    key: str
    value: Any
    timestamp: float
    ttl: int
    hit_count: int = 0


class CacheManager:
    """
    Multi-tier cache manager with L1 (in-memory) and L2 (Redis) caching
    """
    def __init__(self,
                 l1_size: int = 1000,
                 l1_ttl: int = 300,  # 5 minutes
                 l2_ttl: int = 3600,  # 1 hour
                 redis_host: Optional[str] = None,
                 redis_port: Optional[int] = None,
                 redis_db: Optional[int] = None):
        
        self.l1_cache: Dict[str, CacheEntry] = {}
        self.l1_size = l1_size
        self.l1_ttl = l1_ttl
        self.l2_ttl = l2_ttl

        # Cache statistics
        self._total_requests = 0
        self._cache_hits = 0
        self._cache_misses = 0
        
        # Initialize Redis connection if available
        self.redis_client = None
        self.redis_available = False
        
        redis_host = redis_host or os.getenv("REDIS_HOST", "localhost")
        redis_port = redis_port if redis_port is not None else int(os.getenv("REDIS_PORT", "27479"))
        redis_db = redis_db if redis_db is not None else int(os.getenv("REDIS_DB", "0"))
        redis_password = os.getenv("REDIS_PASSWORD") or None
        redis_ssl = os.getenv("REDIS_SSL", "False").lower() in ("true", "1", "yes")

        if REDIS_AVAILABLE:
            try:
                self.redis_client = redis.Redis(
                    host=redis_host,
                    port=redis_port,
                    db=redis_db,
                    password=redis_password,
                    ssl=redis_ssl,
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                    retry_on_timeout=True
                )
                # Test connection
                self.redis_client.ping()
                self.redis_available = True
                logger.info("✅ Redis cache connected successfully")
            except Exception as e:
                logger.warning(f"⚠️ Redis cache unavailable: {e}")
                self.redis_available = False
        else:
            logger.info("ℹ️ Redis not available, using in-memory cache only")
    
    def _generate_cache_key(self, query: str, limit: int, **kwargs) -> str:
        """
        Generate a consistent cache key from query parameters
        """
        key_data = {
            "query": query,
            "limit": limit,
            "params": {k: v for k, v in kwargs.items() if v is not None}
        }
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.md5(key_str.encode()).hexdigest()

    @staticmethod
    def normalize_query_for_cache(query: str) -> str:
        """Normalize query text for consistent cache key generation.

        - Lowercase
        - Strip leading/trailing whitespace
        - Replace multiple spaces with single space
        - Remove punctuation that doesn't affect semantic meaning
          (but keep Vietnamese diacritics)
        """
        normalized = query.strip().lower()
        normalized = re.sub(r"\s+", " ", normalized)
        # Remove common punctuation but keep letters, digits, spaces, and Vietnamese diacritics
        normalized = re.sub(r"[^\w\sàáảạãâầấậẫăằắặẵèéẻẹẽêềếệễìíỉịĩòóỏọõôồốộỗơờớợỡùúủụũưừứựữỳýỷỵỹđ]", "", normalized)
        return normalized.strip()

    def _generate_cache_key_v2(self, query: str, target_date: Optional[str] = None, use_temporal: bool = False) -> str:
        """Generate optimized cache key with higher hit rates.

        Changes from v1:
        - Uses normalized query hash instead of raw query + all params
        - Only includes target_date when temporal is enabled
        - Removes top_k, use_vector, use_graph from key (these affect
          retrieval strategy, not the cached content)

        Format: graphrag:{md5(normalized_query)}:{target_date_or_none}
        """
        normalized = self.normalize_query_for_cache(query)
        query_hash = hashlib.md5(normalized.encode()).hexdigest()

        if use_temporal and target_date:
            return f"graphrag:{query_hash}:{target_date}"
        return f"graphrag:{query_hash}"
    
    def _is_expired(self, entry: CacheEntry) -> bool:
        """
        Check if a cache entry is expired
        """
        return time.time() - entry.timestamp > entry.ttl
    
    def _cleanup_expired(self):
        """
        Remove expired entries from L1 cache
        """
        current_time = time.time()
        expired_keys = [
            key for key, entry in self.l1_cache.items()
            if current_time - entry.timestamp > entry.ttl
        ]
        
        for key in expired_keys:
            del self.l1_cache[key]
        
        if expired_keys:
            logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache (L1 first, then L2)

        Args:
            key: Cache key to retrieve

        Returns:
            Cached value or None if not found/expired
        """
        self._total_requests += 1

        # Check L1 cache first
        if key in self.l1_cache:
            entry = self.l1_cache[key]
            if not self._is_expired(entry):
                entry.hit_count += 1
                self._cache_hits += 1
                logger.debug(f"L1 cache HIT for key: {key[:10]}...")
                return entry.value
            else:
                # Remove expired entry
                del self.l1_cache[key]

        # Check L2 cache (Redis) if available
        if self.redis_available:
            try:
                cached_value = self.redis_client.get(key)
                if cached_value:
                    value = json.loads(cached_value)
                    # Promote to L1 cache
                    self.l1_cache[key] = CacheEntry(
                        key=key,
                        value=value,
                        timestamp=time.time(),
                        ttl=self.l1_ttl,
                        hit_count=1
                    )
                    # Trim L1 cache if needed
                    self._trim_l1_cache()

                    self._cache_hits += 1
                    logger.debug(f"L2 cache HIT for key: {key[:10]}...")
                    return value
            except Exception as e:
                logger.warning(f"L2 cache GET error: {e}")

        self._cache_misses += 1
        logger.debug(f"Cache MISS for key: {key[:10]}...")
        return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        """
        Set value in cache (both L1 and L2)
        
        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if None)
        """
        actual_ttl = ttl if ttl is not None else self.l1_ttl
        
        # Set in L1 cache
        self.l1_cache[key] = CacheEntry(
            key=key,
            value=value,
            timestamp=time.time(),
            ttl=actual_ttl,
            hit_count=0
        )
        
        # Trim L1 cache if needed
        self._trim_l1_cache()
        
        # Set in L2 cache (Redis) if available
        if self.redis_available:
            try:
                l2_ttl = ttl if ttl is not None else self.l2_ttl
                self.redis_client.setex(
                    key,
                    l2_ttl,
                    json.dumps(value, default=str)
                )
                logger.debug(f"Set L2 cache for key: {key[:10]}...")
            except Exception as e:
                logger.warning(f"L2 cache SET error: {e}")
    
    def _trim_l1_cache(self):
        """
        Trim L1 cache if it exceeds the maximum size
        """
        if len(self.l1_cache) > self.l1_size:
            # Remove oldest entries based on timestamp
            sorted_entries = sorted(
                self.l1_cache.items(),
                key=lambda item: item[1].timestamp
            )
            
            keys_to_remove = len(self.l1_cache) - self.l1_size + (self.l1_size // 10)  # Keep some buffer
            for i in range(min(keys_to_remove, len(sorted_entries))):
                key, _ = sorted_entries[i]
                del self.l1_cache[key]
    
    def delete(self, key: str):
        """
        Delete a key from both L1 and L2 caches
        
        Args:
            key: Cache key to delete
        """
        # Delete from L1
        if key in self.l1_cache:
            del self.l1_cache[key]
        
        # Delete from L2 (Redis) if available
        if self.redis_available:
            try:
                self.redis_client.delete(key)
            except Exception as e:
                logger.warning(f"L2 cache DELETE error: {e}")
    
    def clear(self):
        """
        Clear both L1 and L2 caches
        """
        self.l1_cache.clear()
        
        if self.redis_available:
            try:
                # Clear all keys with our prefix (if using prefixes)
                # For now, flush the entire database - in production, use a more targeted approach
                self.redis_client.flushdb()
            except Exception as e:
                logger.warning(f"Cache CLEAR error: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics

        Returns:
            Dictionary with cache statistics
        """
        self._cleanup_expired()

        total_entries = len(self.l1_cache)
        total_hits = sum(entry.hit_count for entry in self.l1_cache.values())

        stats = {
            "l1_cache_size": total_entries,
            "l1_cache_max_size": self.l1_size,
            "l1_cache_utilization": total_entries / self.l1_size if self.l1_size > 0 else 0,
            "l1_total_hits": total_hits,
            "l1_average_hits_per_entry": total_hits / total_entries if total_entries > 0 else 0,
            "redis_available": self.redis_available,
            "timestamp": datetime.now().isoformat(),
            "total_requests": self._total_requests,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "hit_rate": self.get_hit_rate(),
        }

        if self.redis_available:
            try:
                redis_info = self.redis_client.info()
                stats["redis_connected_clients"] = redis_info.get("connected_clients", 0)
                stats["redis_used_memory"] = redis_info.get("used_memory_human", "N/A")
                stats["redis_keyspace_hits"] = redis_info.get("keyspace_hits", 0)
                stats["redis_keyspace_misses"] = redis_info.get("keyspace_misses", 0)

                hit_rate = (stats["redis_keyspace_hits"] /
                           (stats["redis_keyspace_hits"] + stats["redis_keyspace_misses"])) if (stats["redis_keyspace_hits"] + stats["redis_keyspace_misses"]) > 0 else 0
                stats["redis_hit_rate"] = hit_rate
            except Exception as e:
                logger.warning(f"Could not get Redis info: {e}")

        return stats

    def get_hit_rate(self) -> float:
        """Return cache hit rate (hits / total requests)."""
        if self._total_requests == 0:
            return 0.0
        return self._cache_hits / self._total_requests

    def warm_cache(self, queries: List[str], retriever, config, ttl: int = 300):
        """Pre-populate cache for common queries (e.g., FAQ-style queries).

        Args:
            queries: List of query strings to pre-cache
            retriever: GraphRAGRetriever instance to execute queries
            config: GraphRAGConfig for retrieval settings
            ttl: Time-to-live for cached results in seconds
        """
        import asyncio

        async def _warm():
            for query in queries:
                try:
                    cache_key = self._generate_cache_key_v2(
                        query,
                        target_date=config.target_date,
                        use_temporal=config.use_temporal,
                    )
                    if self.get(cache_key) is None:
                        result = await retriever.retrieve_with_config(query, config)
                        self.set(cache_key, {"results": result.results}, ttl=ttl)
                        logger.info(f"Cache warmed for query: {query[:50]}...")
                except Exception as e:
                    logger.warning(f"Failed to warm cache for '{query[:50]}': {e}")

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import nest_asyncio
                nest_asyncio.apply()
                loop.run_until_complete(_warm())
            else:
                asyncio.run(_warm())
        except Exception as e:
            logger.warning(f"Cache warming failed: {e}")
    
    def invalidate_prefix(self, prefix: str):
        """
        Invalidate all cache entries with a given prefix
        
        Args:
            prefix: Prefix to match for invalidation
        """
        # Invalidate L1 cache
        keys_to_delete = [key for key in self.l1_cache if key.startswith(prefix)]
        for key in keys_to_delete:
            del self.l1_cache[key]
        
        # Invalidate L2 cache (Redis) if available
        if self.redis_available:
            try:
                # Use SCAN to find keys with prefix (more efficient than KEYS)
                cursor = 0
                while True:
                    cursor, keys = self.redis_client.scan(cursor=cursor, match=f"{prefix}*")
                    if keys:
                        self.redis_client.delete(*keys)
                    if cursor == 0:
                        break
            except Exception as e:
                logger.warning(f"L2 cache PREFIX INVALIDATION error: {e}")


def cached(ttl: int = 300, cache_manager: Optional[CacheManager] = None):
    """
    Decorator to add caching to functions
    
    Args:
        ttl: Time-to-live for cached results in seconds
        cache_manager: Cache manager instance (creates default if None)
        
    Returns:
        Decorated function with caching capability
    """
    def decorator(func):
        nonlocal cache_manager
        if cache_manager is None:
            cache_manager = CacheManager()
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            query = kwargs.get('query', args[0] if args else '')
            limit = kwargs.get('limit', args[1] if len(args) > 1 else 10)
            cache_key = cache_manager._generate_cache_key(query, limit, **kwargs)
            
            # Try to get from cache first
            cached_result = cache_manager.get(cache_key)
            if cached_result is not None:
                logger.info(f"Cache HIT for query: {query[:50]}...")
                return cached_result
            
            # Execute function
            result = await func(*args, **kwargs)
            
            # Cache the result
            cache_manager.set(cache_key, result, ttl)
            logger.info(f"Cache SET for query: {query[:50]}...")
            
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            query = kwargs.get('query', args[0] if args else '')
            limit = kwargs.get('limit', args[1] if len(args) > 1 else 10)
            cache_key = cache_manager._generate_cache_key(query, limit, **kwargs)
            
            # Try to get from cache first
            cached_result = cache_manager.get(cache_key)
            if cached_result is not None:
                logger.info(f"Cache HIT for query: {query[:50]}...")
                return cached_result
            
            # Execute function
            result = func(*args, **kwargs)
            
            # Cache the result
            cache_manager.set(cache_key, result, ttl)
            logger.info(f"Cache SET for query: {query[:50]}...")
            
            return result
        
        # Return appropriate wrapper based on function type
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator


# Global cache instance
_global_cache_manager = None


def get_global_cache_manager() -> CacheManager:
    """
    Get the global cache manager instance
    
    Returns:
        Global CacheManager instance
    """
    global _global_cache_manager
    if _global_cache_manager is None:
        _global_cache_manager = CacheManager()
    return _global_cache_manager


def clear_global_cache():
    """
    Clear the global cache
    """
    global _global_cache_manager
    if _global_cache_manager:
        _global_cache_manager.clear()
        logger.info("Global cache cleared")


# Example usage
if __name__ == "__main__":
    import asyncio
    
    # Test the cache manager
    cache = CacheManager(l1_size=100, l1_ttl=60, l2_ttl=300)
    
    # Test basic operations
    test_key = "test_query:what is tuition fee regulation"
    test_value = {
        "results": [
            {"id": "doc1", "content": "University tuition fees are regulated by Ministry of Education", "score": 0.85},
            {"id": "doc2", "content": "Annual tuition fee increases are limited to 5%", "score": 0.78}
        ],
        "query": "tuition fee regulation",
        "timestamp": datetime.now().isoformat()
    }
    
    # Set value in cache
    cache.set(test_key, test_value)
    print("✅ Set value in cache")
    
    # Get value from cache
    retrieved_value = cache.get(test_key)
    print(f"✅ Retrieved value from cache: {retrieved_value is not None}")
    
    # Check stats
    stats = cache.get_stats()
    print(f"📊 Cache stats: size={stats['l1_cache_size']}/{stats['l1_cache_max_size']}")
    
    # Test with decorator
    @cached(ttl=120)
    def expensive_search(query: str, limit: int = 5):
        print(f"Executing expensive search for: {query}")
        time.sleep(0.1)  # Simulate expensive operation
        return [{"id": f"result_{i}", "content": f"Content for {query}", "score": 0.9-i*0.1} for i in range(limit)]
    
    # First call - should execute function
    print("\nFirst call (should execute function):")
    result1 = expensive_search("học phí đại học", limit=3)
    print(f"Got {len(result1)} results")
    
    # Second call - should get from cache
    print("\nSecond call (should get from cache):")
    result2 = expensive_search("học phí đại học", limit=3)
    print(f"Got {len(result2)} results")
    
    # Show stats again
    stats = cache.get_stats()
    print(f"\n📊 Final cache stats: {stats}")
    
    print("\n✅ Cache manager testing completed!")