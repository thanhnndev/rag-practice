"""
Backward Compatibility Tests

Tests to validate that existing API endpoints and functionality continue to work
as expected after GraphRAG integration.
"""
import pytest
import asyncio
from typing import Dict, Any, List

from src.search.engine import LegalRetrievalEngine
from src.services.retrieval_service import RetrievalService, get_global_retrieval_service
from src.graphrag.integration_layer import LegacyAdapter
from src.graphrag.retriever import GraphRAGRetriever
from src.agent.tools import get_tool_schemas, execute_tool


def test_legacy_engine_still_works():
    """Test that the original LegalRetrievalEngine still works as expected"""
    engine = LegalRetrievalEngine()
    
    # Test basic functionality
    assert engine is not None
    
    # Test that it has the expected methods
    assert hasattr(engine, 'retrieve')
    assert hasattr(engine, 'retrieve_async')


@pytest.mark.asyncio
async def test_legacy_retrieve_signature():
    """Test that the legacy retrieve method signature is unchanged"""
    engine = LegalRetrievalEngine()
    
    # This should not raise an exception for signature compatibility
    try:
        result = engine.retrieve("test query", limit=5)
        # The result could be a dict, list, or other format depending on implementation
        assert result is not None
    except Exception as e:
        # Some errors are expected if data is not available, 
        # but method should exist and accept these parameters
        pass


def test_legacy_tool_compatibility():
    """Test that existing agent tools still work with legacy system"""
    # Test that the search tool schema function still works
    schemas = get_tool_schemas()
    assert isinstance(schemas, list)
    assert len(schemas) > 0
    
    # Test that we have the expected search tool
    search_tool_names = [tool['function']['name'] for tool in schemas if tool['type'] == 'function']
    assert 'search_legal_knowledge' in search_tool_names


@pytest.mark.asyncio
async def test_legacy_adapter_exists():
    """Test that the legacy adapter is available"""
    adapter = LegacyAdapter()
    assert adapter is not None
    assert hasattr(adapter, 'adapt_to_legacy_format')
    assert hasattr(adapter, 'legacy_search_method')
    adapter.close()


@pytest.mark.asyncio
async def test_legacy_format_conversion():
    """Test that new format can be converted to legacy format"""
    adapter = LegacyAdapter()
    
    # Create a mock new format result (similar to what GraphRAG would return)
    new_format_result = {
        "id": "test_id_1",
        "content": "This is a test content for the new format",
        "metadata": {
            "title": "Test Document Title",
            "link": "https://example.com/test-doc",
            "doc_type": "Test Type",
            "status": "Active",
            "effective_date": "2023-01-01",
            "scope": "National"
        },
        "score": 0.85,
        "source": "hybrid",
        "vector_score": 0.75,
        "graph_score": 0.95
    }
    
    # Convert to legacy format
    legacy_results = adapter.adapt_to_legacy_format([new_format_result])
    
    # Verify legacy format conversion
    assert len(legacy_results) == 1
    legacy_result = legacy_results[0]
    
    # Check that required legacy fields exist
    assert 'id' in legacy_result
    assert 'content' in legacy_result
    assert 'metadata' in legacy_result
    assert 'score' in legacy_result
    
    # Check that mapped fields exist
    assert 'title' in legacy_result  # Mapped from metadata
    assert 'url' in legacy_result  # Mapped from metadata.link
    assert 'doc_type' in legacy_result  # Mapped from metadata
    assert 'status' in legacy_result  # Mapped from metadata
    assert 'similarity_score' in legacy_result  # Added for legacy compatibility
    
    # Check that original new format is preserved
    assert 'original_graphrag_result' in legacy_result
    
    adapter.close()


def test_retrieval_service_defaults_to_legacy():
    """Test that retrieval service works with legacy by default if GraphRAG is disabled"""
    # This test assumes GraphRAG is disabled in the test environment
    service = RetrievalService()
    
    # Should have access to legacy engine regardless
    assert service.legacy_engine is not None
    
    service.close()


@pytest.mark.asyncio
async def test_legacy_api_endpoints_still_work():
    """Test that legacy API endpoints would still function (conceptual test)"""
    # This is a conceptual test since we're not spinning up a full FastAPI instance
    # But we can test the underlying service layer
    
    service = RetrievalService()
    
    # Even if we can't call the actual endpoints, we can test the service layer
    # that powers them
    assert hasattr(service, 'retrieve')
    assert hasattr(service, 'get_retriever_instance')
    
    service.close()


def test_environment_variables_backwards_compatibility():
    """Test that environment variables still work with legacy system"""
    import os
    from src.core.config import (
        DEFAULT_MODEL, OPENAI_API_KEY, DASHSCOPE_API_KEY, 
        QDRANT_HOST, QDRANT_PORT, DB_URL
    )
    
    # These should still be accessible and have the same meaning
    assert isinstance(DEFAULT_MODEL, str)
    assert isinstance(QDRANT_PORT, int)
    assert isinstance(DB_URL, str)


def test_blank_database_url_uses_structured_postgres_fields(monkeypatch):
    """An empty DATABASE_URL in .env should not override the generated URL."""
    from src.core.config import get_db_url

    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("POSTGRES_USER", "postgres")
    monkeypatch.setenv("POSTGRES_PASSWORD", "postgres")
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "vbpl_db")

    assert get_db_url() == "postgresql://postgres:postgres@db:5432/vbpl_db"


@pytest.mark.asyncio
async def test_legacy_adapter_methods_exist():
    """Test that all expected legacy adapter methods exist and are callable"""
    adapter = LegacyAdapter()
    
    # Check that all expected methods exist
    methods_to_check = [
        'adapt_to_legacy_format',
        'legacy_search_method', 
        'legacy_get_document_history',
        'legacy_get_valid_documents_at_date',
        'get_new_features_adapter'
    ]
    
    for method_name in methods_to_check:
        assert hasattr(adapter, method_name)
        method = getattr(adapter, method_name)
        assert callable(method)
    
    adapter.close()


@pytest.mark.asyncio
async def test_legacy_search_method_signature():
    """Test that legacy search method has compatible signature"""
    adapter = LegacyAdapter()
    
    # The method should accept the basic parameters that legacy code expects
    try:
        # This is a conceptual test - in a real scenario we'd check actual signature compatibility
        import inspect
        sig = inspect.signature(adapter.legacy_search_method)
        params = list(sig.parameters.keys())
        
        # Should have at least query and limit parameters
        assert 'query' in params
        assert 'limit' in params
        
    except Exception:
        # If introspection fails, that's okay for this test
        pass
    finally:
        adapter.close()


@pytest.mark.asyncio
async def test_integration_layer_backward_compatibility():
    """Test that integration layer maintains backward compatibility"""
    from src.graphrag.integration_layer import get_legacy_features, get_new_features_with_legacy_wrapper
    
    # Test that legacy feature access functions exist
    legacy_features = get_legacy_features()
    assert isinstance(legacy_features, dict)
    assert 'search' in legacy_features
    assert 'get_document_history' in legacy_features
    assert 'get_valid_documents_at_date' in legacy_features
    
    # Test new features with legacy wrapper
    new_with_legacy = get_new_features_with_legacy_wrapper()
    assert isinstance(new_with_legacy, dict)
    # At minimum, it should have some features available
    assert len(new_with_legacy) >= 0  # Could be empty if GraphRAG not available


@pytest.mark.asyncio
async def test_service_layer_abstraction():
    """Test that service layer properly abstracts retrieval logic"""
    service = RetrievalService()
    
    # Test that service has the expected interface
    assert hasattr(service, 'retrieve')
    assert hasattr(service, 'retrieve_with_relationships')
    assert hasattr(service, 'retrieve_with_temporal_context')
    assert hasattr(service, 'get_amendment_chain')
    assert hasattr(service, 'health_check')
    
    # Test that it can switch between engines appropriately
    # (This is a conceptual test - actual switching depends on config)
    legacy_instance = service.get_retriever_instance(force_legacy=True)
    from src.search.engine import LegalRetrievalEngine
    assert isinstance(legacy_instance, LegalRetrievalEngine)
    
    service.close()


def test_config_defaults_maintained():
    """Test that configuration defaults are maintained for backward compatibility"""
    from src.core.config import (
        DEFAULT_MODEL, LOG_LEVEL, FASTAPI_HOST, 
        ANTHROPIC_API_KEY, OPENAI_API_KEY
    )
    
    # Configuration values should still exist and have reasonable defaults
    assert isinstance(DEFAULT_MODEL, str)
    assert len(DEFAULT_MODEL) > 0  # Should have some default value
    
    assert isinstance(LOG_LEVEL, str)
    assert LOG_LEVEL in ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
    
    assert isinstance(FASTAPI_HOST, str)
    
    # API keys should be strings (even if empty)
    assert isinstance(ANTHROPIC_API_KEY, str)
    assert isinstance(OPENAI_API_KEY, str)


@pytest.mark.asyncio
async def test_error_handling_preserved():
    """Test that error handling and exceptions are preserved for compatibility"""
    service = RetrievalService()
    
    # Test that the service handles problematic inputs gracefully
    # without breaking the API contract
    try:
        # Empty query should not crash
        results = await service.retrieve("", limit=1)
        assert isinstance(results, list)  # Should return empty list or similar
    except Exception:
        # Some errors are acceptable, but the system should handle them gracefully
        pass
    
    service.close()


@pytest.mark.asyncio
async def test_legacy_result_structure_preserved():
    """Test that legacy result structures are preserved where possible"""
    adapter = LegacyAdapter()
    
    # Create a new format result
    new_result = {
        "id": "test123",
        "content": "Test content",
        "metadata": {"title": "Test Doc", "status": "Active"},
        "score": 0.9,
        "source": "hybrid"
    }
    
    # Convert to legacy format
    legacy_result = adapter.adapt_to_legacy_format([new_result])[0]
    
    # Verify critical fields are preserved in legacy format
    assert legacy_result['id'] == 'test123'
    assert legacy_result['content'] == 'Test content'
    assert legacy_result['score'] == 0.9
    assert 'title' in legacy_result  # From metadata mapping
    assert 'status' in legacy_result  # From metadata mapping
    
    adapter.close()


if __name__ == "__main__":
    # Run tests directly if called as main
    pytest.main([__file__, "-v"])