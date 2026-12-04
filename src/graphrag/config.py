"""
GraphRAGConfig - Configuration dataclass for controlling pipeline behavior.

Provides a unified configuration object that the unified GraphRAG pipeline
uses to decide which retrieval paths to activate, with what parameters.
"""
from dataclasses import dataclass, field
from typing import Optional, List
from qdrant_client.models import Filter


@dataclass
class GraphRAGConfig:
    """Configuration that controls GraphRAG pipeline behavior.

    Attributes:
        use_vector: Enable vector (Qdrant) search path.
        use_graph: Enable graph (Neo4j) search path.
        use_relationships: Traverse document relationships (AMENDS, REPLACES, etc.).
        graph_depth: Depth of graph traversal (hops from seed documents).
        graph_limit: Maximum number of results from graph search.
        qdrant_top_k: Top-K for Qdrant vector/hybrid search.
        output_limit: Maximum number of results to return.
        rerank_input_limit: Max candidates sent to reranker.
        mmr_per_doc_limit: Max snippets per document in final output.
        expanded_query: Synonym-expanded query for BM25/Neo4j fulltext search.
        paraphrases: Alternative phrasings for ambiguous queries.
        use_paraphrase_expansion: Whether to activate paraphrase search.
        use_rerank: Enable neural reranking on fused results.
        use_temporal: Apply temporal reasoning for document validity dates.
        use_cache: Enable semantic result caching.
        target_date: Reference date for temporal filtering (YYYY-MM-DD).
        metadata_filter: Qdrant filter for metadata-scoped queries.
        vector_weight: Weight for vector scores in fusion (0.0-1.0).
        graph_weight: Weight for graph scores in fusion (0.0-1.0).
        is_faq_shortcut: True if query matched a FAQ entry (skip retrieval).
        faq_answer: Pre-computed FAQ answer when is_faq_shortcut is True.
    """
    use_vector: bool = True
    use_graph: bool = True
    use_relationships: bool = False
    graph_depth: int = 1
    graph_limit: int = 10
    qdrant_top_k: int = 30
    output_limit: int = 10
    rerank_input_limit: int = 20
    mmr_per_doc_limit: int = 3
    expanded_query: Optional[str] = None
    paraphrases: List[str] = field(default_factory=list)
    use_paraphrase_expansion: bool = False
    use_rerank: bool = True
    use_temporal: bool = False
    use_cache: bool = True
    target_date: Optional[str] = None
    metadata_filter: Optional[Filter] = None
    vector_weight: float = 0.3
    graph_weight: float = 0.7
    is_faq_shortcut: bool = False
    faq_answer: Optional[str] = None

    def __post_init__(self):
        """Normalize weights so they sum to 1.0."""
        total = self.vector_weight + self.graph_weight
        if total > 0:
            self.vector_weight = self.vector_weight / total
            self.graph_weight = self.graph_weight / total

    @classmethod
    def vector_only(cls, top_k: int = 20, **overrides) -> "GraphRAGConfig":
        """Factory: vector-only config (graph disabled)."""
        return cls(
            use_vector=True,
            use_graph=False,
            use_relationships=False,
            qdrant_top_k=top_k,
            vector_weight=1.0,
            graph_weight=0.0,
            **overrides,
        )

    @classmethod
    def graph_only(cls, limit: int = 20, depth: int = 1, **overrides) -> "GraphRAGConfig":
        """Factory: graph-only config (vector disabled)."""
        return cls(
            use_vector=False,
            use_graph=True,
            use_relationships=False,
            graph_limit=limit,
            graph_depth=depth,
            vector_weight=0.0,
            graph_weight=1.0,
            **overrides,
        )

    @classmethod
    def hybrid(cls, top_k: int = 30, limit: int = 10, **overrides) -> "GraphRAGConfig":
        """Factory: balanced hybrid config."""
        return cls(
            use_vector=True,
            use_graph=True,
            use_relationships=False,
            qdrant_top_k=top_k,
            graph_limit=limit,
            **overrides,
        )
