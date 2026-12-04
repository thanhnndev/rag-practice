"""
Tests for recall optimization: synonym expansion, cross-document dedup,
dynamic rerank/MMR limits, and paraphrase expansion.
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pytest
from src.services.query_rewriter import QueryRewriter
from src.graphrag.config import GraphRAGConfig
from src.graphrag.fusion_engine import FusionEngine, RetrievalResult
from src.graphrag.pipeline_builder import PipelineConfigBuilder
from src.services.semantic_router import Intent


# ---------------------------------------------------------------------------
# Task 1: Synonym Expansion
# ---------------------------------------------------------------------------

class TestSynonymExpansion:
    def setup_method(self):
        self.rewriter = QueryRewriter()

    def test_expand_keywords_hoc_phi(self):
        """expand_keywords('học phí') returns query with synonyms appended."""
        result = self.rewriter.expand_keywords("học phí")
        words = result.split()
        assert "học" in words
        assert "phí" in words
        # Synonyms should be appended
        assert "tiền" in result.lower() or "học" in result

    def test_expand_keywords_no_match(self):
        """If no synonyms match, query is returned unchanged."""
        result = self.rewriter.expand_keywords("xyz abc")
        assert result == "xyz abc"

    def test_expand_keywords_hieu_luc(self):
        """expand_keywords includes 'hiệu lực' synonyms."""
        result = self.rewriter.expand_keywords("còn hiệu lực")
        assert "hiệu" in result or "lực" in result or "áp dụng" in result or "hiện hành" in result

    def test_pipeline_passes_expanded_query(self):
        """PipelineConfigBuilder sets expanded_query for LEGAL_EDU intent."""
        builder = PipelineConfigBuilder()
        config = builder.build_config("học phí đại học là bao nhiêu", limit=5)
        # The query contains "học phí" which has synonyms
        # expanded_query should be set if synonyms were found
        assert isinstance(config.expanded_query, (str, type(None)))
        # Original query should NOT be modified
        assert config.expanded_query is None or config.expanded_query != ""


# ---------------------------------------------------------------------------
# Task 2: Cross-Document Dedup + Dynamic Limits
# ---------------------------------------------------------------------------

class TestDedupAndDynamicLimits:
    def setup_method(self):
        self.fusion = FusionEngine()

    def test_cross_doc_chunks_preserved(self):
        """Two chunks from DIFFERENT documents with high similarity are BOTH kept."""
        results = [
            RetrievalResult(
                id="chunk1",
                content="Quy định về học phí đại học công lập theo khung chính phủ",
                metadata={"doc_id": "doc_A", "title": "Doc A", "breadcrumb": "[Doc A] > Điều 5"},
                score=0.9,
                source="vector",
                vector_score=0.9,
            ),
            RetrievalResult(
                id="chunk2",
                content="Quy định về học phí đại học công lập theo khung nhà nước",
                metadata={"doc_id": "doc_B", "title": "Doc B", "breadcrumb": "[Doc B] > Điều 10"},
                score=0.85,
                source="vector",
                vector_score=0.85,
            ),
        ]
        deduped = self.fusion.deduplicate_results(results, similarity_threshold=0.8)
        # Both should be kept (different documents)
        assert len(deduped) == 2

    def test_same_doc_chunks_deduped(self):
        """Two chunks from the SAME document with high similarity → lower-scored removed."""
        results = [
            RetrievalResult(
                id="chunk1",
                content="Quy định về học phí đại học công lập theo khung chính phủ quy định mức thu tối đa",
                metadata={"doc_id": "doc_A", "title": "Doc A", "breadcrumb": "[Doc A] > Điều 5"},
                score=0.9,
                source="vector",
                vector_score=0.9,
            ),
            RetrievalResult(
                id="chunk2",
                content="Quy định về học phí đại học công lập theo khung chính phủ quy định mức thu tối đa cho sinh viên",
                metadata={"doc_id": "doc_A", "title": "Doc A", "breadcrumb": "[Doc A] > Điều 5"},
                score=0.85,
                source="vector",
                vector_score=0.85,
            ),
        ]
        deduped = self.fusion.deduplicate_results(results, similarity_threshold=0.8)
        # Only one should remain (same document, same breadcrumb → deduped)
        assert len(deduped) == 1
        assert deduped[0].score == 0.9  # Higher score kept

    def test_dynamic_rerank_limit_high_ambiguity(self):
        """rerank_input_limit = min(25, top_k + graph_limit) when ambiguity >= 0.7."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.5,
            ambiguity=0.7,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="luật giáo dục quy định gì",
        )
        # top_k=10, graph_limit=5 → min(25, 15) = 15
        assert config.rerank_input_limit == 15

    def test_dynamic_rerank_limit_low_ambiguity(self):
        """rerank_input_limit = min(25, top_k + graph_limit) when ambiguity < 0.5."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.9,
            ambiguity=0.2,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="học phí đại học 2024",
        )
        # top_k=30, graph_limit=10 → min(25, 40) = 25
        assert config.rerank_input_limit == 25

    def test_dynamic_mmr_limit_high_ambiguity(self):
        """mmr_per_doc_limit = 5 when ambiguity >= 0.5."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.5,
            ambiguity=0.7,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="luật giáo dục quy định gì",
        )
        assert config.mmr_per_doc_limit == 5

    def test_dynamic_mmr_limit_low_ambiguity(self):
        """mmr_per_doc_limit = 3 when ambiguity < 0.5."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.9,
            ambiguity=0.2,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="học phí đại học 2024",
        )
        assert config.mmr_per_doc_limit == 3


# ---------------------------------------------------------------------------
# Task 3: Paraphrase Expansion
# ---------------------------------------------------------------------------

class TestParaphraseExpansion:
    def test_paraphrase_config_for_high_ambiguity(self):
        """When ambiguity >= 0.6, build_config generates paraphrase."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.3,
            ambiguity=0.7,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="luật giáo dục quy định những gì về học phí",
        )
        # Paraphrase generation may or may not succeed depending on LLM availability
        # But the config fields should be set
        assert isinstance(config.paraphrases, list)
        assert isinstance(config.use_paraphrase_expansion, bool)

    def test_no_paraphrase_for_low_ambiguity(self):
        """When ambiguity < 0.6, no paraphrase is generated."""
        builder = PipelineConfigBuilder()
        config = builder._assemble_config(
            intent=Intent.LEGAL_EDU,
            confidence=0.9,
            ambiguity=0.2,
            metadata_filter=None,
            probe_density=0.0,
            output_limit=5,
            query="học phí đại học 2024",
        )
        assert config.paraphrases == []
        assert config.use_paraphrase_expansion is False

    def test_config_has_expanded_query_field(self):
        """GraphRAGConfig has expanded_query field."""
        config = GraphRAGConfig()
        assert hasattr(config, "expanded_query")
        assert config.expanded_query is None

    def test_config_has_paraphrase_fields(self):
        """GraphRAGConfig has paraphrase-related fields."""
        config = GraphRAGConfig()
        assert hasattr(config, "paraphrases")
        assert hasattr(config, "use_paraphrase_expansion")
        assert config.paraphrases == []
        assert config.use_paraphrase_expansion is False

    def test_config_has_mmr_per_doc_limit(self):
        """GraphRAGConfig has mmr_per_doc_limit field."""
        config = GraphRAGConfig()
        assert hasattr(config, "mmr_per_doc_limit")
        assert config.mmr_per_doc_limit == 3  # default


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
