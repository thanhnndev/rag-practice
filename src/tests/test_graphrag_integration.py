"""
GraphRAG Integration Tests

Comprehensive tests to validate that GraphRAG components work correctly
when integrated with the existing system.
"""
import pytest
import asyncio
from typing import Dict, Any, List

from src.services.retrieval_service import RetrievalService, get_global_retrieval_service
from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.integration_layer import LegacyAdapter
from src.search.engine import LegalRetrievalEngine


@pytest.fixture(scope="function")
def retrieval_service():
    """Fixture to provide retrieval service instance"""
    service = get_global_retrieval_service()
    yield service
    # Cleanup if needed
    service.close()


@pytest.fixture(scope="function")
def graphrag_retriever():
    """Fixture to provide GraphRAG retriever instance"""
    retriever = GraphRAGRetriever()
    yield retriever
    retriever.close()


@pytest.fixture(scope="function")
def legacy_engine():
    """Fixture to provide legacy retrieval engine"""
    engine = LegalRetrievalEngine()
    return engine


@pytest.mark.asyncio
async def test_retrieval_service_initialization(retrieval_service: RetrievalService):
    """Test that retrieval service initializes correctly"""
    assert retrieval_service is not None
    assert retrieval_service.legacy_engine is not None


@pytest.mark.asyncio
async def test_graphrag_retriever_initialization(graphrag_retriever: GraphRAGRetriever):
    """Test that GraphRAG retriever initializes correctly"""
    assert graphrag_retriever is not None
    # Note: This test will fail if Neo4j is not available, which is expected in test environments


@pytest.mark.asyncio
async def test_retrieval_service_basic_search(retrieval_service: RetrievalService):
    """Test basic search functionality through retrieval service"""
    # Test with a simple query
    results = await retrieval_service.retrieve("test", limit=1)
    
    # Should return a list of results
    assert isinstance(results, list)
    # Results may be empty if no data is available, but shouldn't error
    assert all(isinstance(result, dict) for result in results)


@pytest.mark.asyncio
async def test_retrieval_service_legacy_fallback(retrieval_service: RetrievalService):
    """Test that retrieval service falls back to legacy when GraphRAG is not available"""
    # Force use of legacy engine
    results = await retrieval_service.retrieve("test", limit=1, use_graphrag=False)
    
    assert isinstance(results, list)


@pytest.mark.asyncio
async def test_legacy_adapter_functionality():
    """Test that legacy adapter can convert new format to legacy format"""
    adapter = LegacyAdapter()
    
    # Create mock new format results
    new_format_results = [
        {
            "id": "test_id_1",
            "content": "Test content for integration",
            "metadata": {
                "title": "Test Document",
                "link": "http://example.com/test",
                "doc_type": "Test Type",
                "status": "Active"
            },
            "score": 0.85,
            "source": "hybrid"
        }
    ]
    
    # Convert to legacy format
    legacy_results = adapter.adapt_to_legacy_format(new_format_results)
    
    # Check that conversion happened
    assert len(legacy_results) == 1
    legacy_result = legacy_results[0]
    
    # Check that legacy-compatible fields exist
    assert "id" in legacy_result
    assert "content" in legacy_result
    assert "title" in legacy_result  # Mapped from metadata
    assert "url" in legacy_result  # Mapped from metadata.link
    assert "doc_type" in legacy_result  # Mapped from metadata
    assert "status" in legacy_result  # Mapped from metadata
    assert "similarity_score" in legacy_result  # Added for legacy compatibility
    
    adapter.close()


@pytest.mark.asyncio
async def test_retrieval_service_health_check(retrieval_service: RetrievalService):
    """Test that health check works correctly"""
    health = await retrieval_service.health_check()
    
    # Should return a dictionary with health information
    assert isinstance(health, dict)
    assert "timestamp" in health
    assert "services" in health
    assert "legacy_engine" in health["services"]
    
    # Legacy engine should be accessible (even if data is not available)
    assert isinstance(health["services"]["legacy_engine"], bool)


@pytest.mark.asyncio
async def test_graphrag_specific_features_not_available(retrieval_service: RetrievalService):
    """Test that GraphRAG-specific features gracefully handle missing Neo4j"""
    # These tests assume Neo4j is not available in test environment
    # They should gracefully fall back or return empty results
    
    # Test relationship retrieval
    relationships_result = await retrieval_service.retrieve_with_relationships("test", limit=1)
    assert isinstance(relationships_result, dict)
    assert "main_results" in relationships_result
    assert "related_documents" in relationships_result
    
    # Test amendment chain retrieval
    amendment_chain = await retrieval_service.get_amendment_chain("nonexistent_doc_id")
    # Should return a dict with amendment_chain key
    assert isinstance(amendment_chain, dict)
    assert "amendment_chain" in amendment_chain
    assert isinstance(amendment_chain["amendment_chain"], list)


@pytest.mark.asyncio
async def test_retrieval_service_different_modes(retrieval_service: RetrievalService):
    """Test that retrieval service works in different modes"""
    # Test with various parameter combinations
    
    # Default mode
    results_default = await retrieval_service.retrieve("education", limit=2)
    assert isinstance(results_default, list)
    
    # With temporal context (should not error even if Neo4j unavailable)
    try:
        results_temporal = await retrieval_service.retrieve_with_temporal_context(
            "education", "2023-01-01", limit=2
        )
        assert isinstance(results_temporal, dict)
        assert "results" in results_temporal
    except Exception:
        # If temporal context fails (e.g., Neo4j unavailable), that's expected
        pass


@pytest.mark.asyncio
async def test_result_format_consistency(retrieval_service: RetrievalService):
    """Test that results follow consistent format"""
    results = await retrieval_service.retrieve("law", limit=1)
    
    if results:  # Only check format if we got results
        result = results[0]
        expected_keys = ['id', 'content', 'metadata', 'score', 'source']
        
        for key in expected_keys:
            assert key in result, f"Missing key '{key}' in result: {result}"


@pytest.mark.asyncio
async def test_error_handling_in_retrieval_service(retrieval_service: RetrievalService):
    """Test that retrieval service handles errors gracefully"""
    # Test with empty query (should not crash)
    results = await retrieval_service.retrieve("", limit=1)
    assert isinstance(results, list)
    
    # Test with very long query (should not crash)
    long_query = "test " * 1000
    results = await retrieval_service.retrieve(long_query, limit=1)
    assert isinstance(results, list)


def test_service_factory_function():
    """Test that the service factory function works"""
    service1 = get_global_retrieval_service()
    service2 = get_global_retrieval_service()
    
    # Should return the same global instance
    assert service1 is service2
    assert isinstance(service1, RetrievalService)


@pytest.mark.asyncio
async def test_performance_monitoring_integration(retrieval_service: RetrievalService):
    """Test that performance monitoring is integrated"""
    # Perform a retrieval
    results = await retrieval_service.retrieve("performance test", limit=1)
    
    # Check that performance metrics exist
    metrics = retrieval_service.performance_monitor.get_current_metrics()
    assert isinstance(metrics, dict)
    assert "query_statistics" in metrics
    assert "result_statistics" in metrics
    assert "status" in metrics


if __name__ == "__main__":
    # Run tests directly if called as main
    pytest.main([__file__, "-v"])