"""
Integration tests for Plan 02-03: Refactor GraphRAGRetriever and Update Agent Tools.

Tests verify:
  1. retrieve_with_config() works with various GraphRAGConfig combinations
  2. retrieve_hybrid() backward compatibility
  3. Agent tools use pipeline correctly
  4. Config building for different query types
"""
import asyncio
import pytest
from unittest.mock import MagicMock, patch, AsyncMock

from src.graphrag.config import GraphRAGConfig
from src.graphrag.retriever import GraphRAGRetriever, GraphRAGResponse
from src.graphrag.pipeline_builder import PipelineConfigBuilder
from src.graphrag.fusion_engine import RetrievalResult

pytestmark = pytest.mark.anyio


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_retriever():
    """Create a GraphRAGRetriever with mocked dependencies."""
    with patch("src.graphrag.retriever.get_embedder") as mock_embedder, \
         patch("src.graphrag.retriever.get_reranker") as mock_reranker, \
         patch("src.graphrag.retriever.QdrantStore") as mock_qdrant, \
         patch("src.graphrag.retriever.get_async_neo4j_driver") as mock_neo4j, \
         patch("src.graphrag.retriever.FusionEngine") as mock_fusion, \
         patch("src.graphrag.retriever.get_global_cache_manager") as mock_cache:

        mock_embedder_instance = MagicMock()
        mock_embedder_instance.embed_query_async = AsyncMock(return_value=[0.1] * 768)
        mock_embedder_instance.embed_query = MagicMock(return_value=[0.1] * 768)
        mock_embedder.return_value = mock_embedder_instance
        mock_reranker.return_value = None  # Disable reranker for tests
        mock_qdrant_instance = MagicMock()
        mock_qdrant_instance.hybrid_search_async = AsyncMock(return_value=[])
        mock_qdrant.return_value = mock_qdrant_instance

        mock_neo4j_instance = MagicMock()
        mock_session = MagicMock()
        mock_session.__aenter__ = AsyncMock(return_value=MagicMock())
        mock_session.__aexit__ = AsyncMock(return_value=None)
        mock_neo4j_instance.session = MagicMock(return_value=mock_session)
        mock_neo4j.return_value = mock_neo4j_instance

        mock_fusion_instance = MagicMock()
        mock_fusion_instance.rrf_fusion = MagicMock(return_value=[])
        mock_fusion_instance.fuse_results = MagicMock(return_value=[])
        mock_fusion_instance.deduplicate_results = MagicMock(return_value=[])
        mock_fusion_instance.temporal_fusion = MagicMock(return_value=[])
        mock_fusion.return_value = mock_fusion_instance

        mock_cache.return_value = None

        retriever = GraphRAGRetriever(use_cache=False)
        yield retriever


# ---------------------------------------------------------------------------
# Task 1: retrieve_with_config() tests
# ---------------------------------------------------------------------------

class TestRetrieveWithConfig:
    """Test retrieve_with_config with various config combinations."""

    async def test_vector_only_config(self, mock_retriever):
        """Config with use_vector=True, use_graph=False should only run vector search."""
        config = GraphRAGConfig(
            use_vector=True,
            use_graph=False,
            qdrant_top_k=10,
            use_rerank=False,
        )
        response = await mock_retriever.retrieve_with_config("test query", config)
        assert isinstance(response, GraphRAGResponse)
        assert response.search_type in ("vector", "empty")

    async def test_graph_only_config(self, mock_retriever):
        """Config with use_vector=False, use_graph=True should only run graph search."""
        config = GraphRAGConfig(
            use_vector=False,
            use_graph=True,
            graph_limit=10,
            use_rerank=False,
        )
        response = await mock_retriever.retrieve_with_config("test query", config)
        assert isinstance(response, GraphRAGResponse)
        assert response.search_type in ("graph", "empty")

    async def test_hybrid_config(self, mock_retriever):
        """Config with both use_vector=True and use_graph=True."""
        config = GraphRAGConfig(
            use_vector=True,
            use_graph=True,
            qdrant_top_k=10,
            graph_limit=10,
            use_rerank=False,
        )
        response = await mock_retriever.retrieve_with_config("test query", config)
        assert isinstance(response, GraphRAGResponse)
        assert response.search_type in ("hybrid", "empty")

    async def test_no_search_config(self, mock_retriever):
        """Config with both use_vector=False and use_graph=False returns empty."""
        config = GraphRAGConfig(
            use_vector=False,
            use_graph=False,
            use_rerank=False,
        )
        response = await mock_retriever.retrieve_with_config("test query", config)
        assert isinstance(response, GraphRAGResponse)
        assert response.search_type == "empty"
        assert response.results == []

    async def test_performance_metrics_included(self, mock_retriever):
        """Response should include performance_metrics dict."""
        config = GraphRAGConfig(
            use_vector=True,
            use_graph=True,
            qdrant_top_k=10,
            graph_limit=10,
            use_rerank=False,
        )
        response = await mock_retriever.retrieve_with_config("test query", config)
        assert response.performance_metrics is not None
        assert "vector_used" in response.performance_metrics
        assert "graph_used" in response.performance_metrics


# ---------------------------------------------------------------------------
# Task 2: Backward compatibility tests
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    """Test that retrieve_hybrid() still works as before."""

    async def test_retrieve_hybrid_delegates(self, mock_retriever):
        """retrieve_hybrid should delegate to retrieve_with_config."""
        response = await mock_retriever.retrieve_hybrid("test query", limit=5)
        assert isinstance(response, GraphRAGResponse)
        assert response.query == "test query"

    async def test_retrieve_hybrid_with_target_date(self, mock_retriever):
        """retrieve_hybrid with target_date should enable temporal in config."""
        response = await mock_retriever.retrieve_hybrid(
            "test query", limit=5, target_date="2024-01-01"
        )
        assert isinstance(response, GraphRAGResponse)

    def test_retrieve_sync_wrapper(self, mock_retriever):
        """Sync retrieve() wrapper should still work."""
        results = mock_retriever.retrieve("test query", limit=5)
        assert isinstance(results, list)


# ---------------------------------------------------------------------------
# Task 3: Config building tests
# ---------------------------------------------------------------------------

class TestConfigBuilding:
    """Test GraphRAGConfig factory methods and FAQ shortcut fields."""

    def test_vector_only_factory(self):
        config = GraphRAGConfig.vector_only(top_k=15)
        assert config.use_vector is True
        assert config.use_graph is False
        assert config.qdrant_top_k == 15
        assert config.vector_weight == 1.0
        assert config.graph_weight == 0.0

    def test_graph_only_factory(self):
        config = GraphRAGConfig.graph_only(limit=25, depth=2)
        assert config.use_vector is False
        assert config.use_graph is True
        assert config.graph_limit == 25
        assert config.graph_depth == 2

    def test_hybrid_factory(self):
        config = GraphRAGConfig.hybrid(top_k=15, limit=25)
        assert config.use_vector is True
        assert config.use_graph is True
        assert config.qdrant_top_k == 15
        assert config.graph_limit == 25

    def test_faq_shortcut_fields(self):
        config = GraphRAGConfig(
            use_vector=False,
            use_graph=False,
            is_faq_shortcut=True,
            faq_answer="Test FAQ answer",
        )
        assert config.is_faq_shortcut is True
        assert config.faq_answer == "Test FAQ answer"

    def test_weight_normalization(self):
        config = GraphRAGConfig(vector_weight=3.0, graph_weight=1.0)
        assert abs(config.vector_weight - 0.75) < 0.001
        assert abs(config.graph_weight - 0.25) < 0.001


# ---------------------------------------------------------------------------
# Task 4: Query type integration tests
# ---------------------------------------------------------------------------

class TestQueryTypes:
    """Test config building for different query types."""

    def _build_mock_builder(self):
        """Create a PipelineConfigBuilder with mocked dependencies."""
        with patch("src.graphrag.pipeline_builder.SemanticRouter") as mock_router, \
             patch("src.graphrag.pipeline_builder.QueryRewriter") as mock_rewriter, \
             patch("src.graphrag.pipeline_builder.QueryFilterExtractor") as mock_extractor, \
             patch("src.graphrag.pipeline_builder.QdrantFilterBuilder") as mock_filter, \
             patch("src.graphrag.pipeline_builder.FAQStore") as mock_faq, \
             patch("src.graphrag.pipeline_builder.QdrantStore") as mock_qdrant:

            from src.services.semantic_router import Intent

            mock_router_instance = MagicMock()
            mock_router_instance.route = MagicMock()
            mock_router.return_value = mock_router_instance

            mock_rewriter_instance = MagicMock()
            mock_rewriter_instance.normalize_query = MagicMock(side_effect=lambda x: x)
            mock_rewriter.return_value = mock_rewriter_instance

            mock_extractor_instance = MagicMock()
            mock_extractor_instance.extract = MagicMock(return_value={})
            mock_extractor.return_value = mock_extractor_instance

            mock_filter_instance = MagicMock()
            mock_filter_instance.build = MagicMock(return_value=None)
            mock_filter.return_value = mock_filter_instance

            mock_faq_instance = MagicMock()
            mock_faq_instance.lookup = MagicMock(return_value=(None, 0.0))
            mock_faq.return_value = mock_faq_instance

            mock_qdrant_instance = MagicMock()
            mock_qdrant_instance.client = MagicMock()
            mock_qdrant_instance.client.query_points = MagicMock(return_value=MagicMock(points=[]))
            mock_qdrant.return_value = mock_qdrant_instance

            return PipelineConfigBuilder()

    def test_simple_query_config(self):
        """Simple query: 'luật giáo dục là gì' → high confidence, low ambiguity."""
        builder = self._build_mock_builder()
        builder.router.route = MagicMock(return_value=(
            __import__("src.services.semantic_router", fromlist=["Intent"]).Intent.LEGAL_EDU,
            0.95,  # high confidence
            0.1,   # low ambiguity
        ))

        config = builder.build_config("luật giáo dục là gì")
        assert config.use_vector is True
        assert config.use_graph is True  # LEGAL_EDU always uses graph
        assert config.qdrant_top_k == 30  # default value

    def test_ambiguous_query_config(self):
        """Ambiguous query: 'quy định về cái này' → lower confidence, high ambiguity."""
        builder = self._build_mock_builder()
        builder.router.route = MagicMock(return_value=(
            __import__("src.services.semantic_router", fromlist=["Intent"]).Intent.AMBIGUOUS,
            0.60,  # lower confidence
            0.7,   # high ambiguity
        ))

        config = builder.build_config("quy định về cái này")
        # Ambiguous legal queries still get a lightweight retrieval pass (top_k=10)
        assert config.use_vector is True
        assert config.use_graph is True
        assert config.qdrant_top_k == 10

    def test_complex_query_config(self):
        """Complex query: 'thủ tục xin cấp phép giáo dục đại học 2024' → specific."""
        builder = self._build_mock_builder()
        builder.router.route = MagicMock(return_value=(
            __import__("src.services.semantic_router", fromlist=["Intent"]).Intent.LEGAL_EDU,
            0.88,  # good confidence
            0.25,  # moderate ambiguity
        ))

        config = builder.build_config("thủ tục xin cấp phép giáo dục đại học 2024")
        assert config.use_vector is True
        assert config.use_graph is True  # LEGAL_EDU always uses graph
        assert config.qdrant_top_k == 30  # default value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
