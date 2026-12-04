"""
PipelineConfigBuilder - Builds GraphRAGConfig dynamically from query features.

Analyzes query intent, confidence, ambiguity, and knowledge-base signals
to produce a GraphRAGConfig tailored to each query's characteristics.
"""
import re
import time
from typing import Optional, Tuple
import logging

from src.graphrag.config import GraphRAGConfig
from src.services.semantic_router import get_semantic_router, SemanticRouter, Intent
from src.core.config import FAQ_SHORTCUT_THRESHOLD, GRAPHRAG_VECTOR_WEIGHT, GRAPHRAG_GRAPH_WEIGHT
from src.services.query_rewriter import QueryRewriter
from src.services.query_analyzer import (
    QueryFilterExtractor,
    QueryFilterGate,
    QdrantFilterBuilder,
    GateState,
)
from src.services.vector_store import QdrantStore
from src.services.faq_store import FAQStore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Decision functions (Task 3)
# ---------------------------------------------------------------------------

def _should_use_graph(confidence: float, ambiguity: float, intent: Intent) -> bool:
    """Determine whether to use Neo4j graph search.

    In legal RAG, even clear and high-confidence queries (LEGAL_EDU) benefit
    immensely from graph traversal to follow relationships (AMENDS, REPLACES, etc.)
    and capture newer, modifying regulations.
    """
    if intent in (Intent.LEGAL_EDU, Intent.AMBIGUOUS):
        return True
    return False


def _should_use_relationships(intent: Intent, ambiguity: float, query: str) -> bool:
    """Determine whether to traverse document relationships in Neo4j.

    Auto-activate when:
    - Intent is LEGAL_EDU and query contains structural legal keywords
    - Ambiguity >= 0.4 (broad legal questions benefit from graph expansion)
    """
    query_lower = query.lower()
    has_structural_keywords = any(
        kw in query_lower for kw in [
            "luật", "bộ luật", "nghị định", "thông tư", "quyết định",
            "văn bản", "pháp lý", "số hiệu",
        ]
    )
    has_year_or_number = bool(re.search(r"\b(20\d{2}|19\d{2}|\d+/\d+)\b", query_lower))
    has_article_clause = bool(re.search(r"(điều\s+\d+|khoản\s+\d+|điểm\s+[a-zđ]+)", query_lower))
    has_edu_topic = any(
        kw in query_lower for kw in [
            "học phí", "lương", "phụ cấp", "thăng hạng", "biên chế",
            "tuyển sinh", "học bổng", "giáo viên", "giảng viên",
            "mầm non", "tiểu học", "trung học", "đại học",
        ]
    )

    if intent == Intent.LEGAL_EDU and (has_structural_keywords or has_year_or_number or has_article_clause or has_edu_topic):
        return True
    if ambiguity >= 0.4 and intent in (Intent.LEGAL_EDU, Intent.AMBIGUOUS):
        return True
    return False


def _dynamic_top_k(ambiguity: float, confidence: float, intent: Optional[Intent] = None) -> int:
    """Determine Qdrant top-K based on query clarity.

    - If query is ambiguous: return 10 as light fallback retrieval.
    - Else: return 30 to cast a wide candidate pool and avoid choking recall.
    """
    if intent == Intent.AMBIGUOUS or ambiguity >= 0.7:
        return 10
    return 30


def _dynamic_graph_limit(intent: Intent, ambiguity: float) -> int:
    """Determine graph search limit based on query type.

    - If query is ambiguous: return 5 as light fallback retrieval.
    - Else: return 10 to cast a wide candidate pool and avoid choking recall.
    """
    if intent == Intent.AMBIGUOUS or ambiguity >= 0.7:
        return 5
    return 10


def _dynamic_weights(intent: Intent, query: str, ambiguity: float) -> tuple[float, float]:
    """Adjust vector/graph weights based on query type.
    
    - Entity-specific queries (named documents, persons, places): boost graph
    - Keyword/topic queries: boost vector
    - Ambiguous queries: balanced
    """
    # Check for entity-specific patterns
    entity_patterns = [
        r"nghị định\s+\d+",
        r"thông tư\s+\d+",
        r"quyết định\s+\d+",
        r"luật\s+\d+",
        r"nghị quyết\s+\d+",
        r"tỉnh\s+\w+",
        r"huyện\s+\w+",
        r"thành phố\s+\w+",
    ]
    
    has_entity = any(re.search(p, query.lower()) for p in entity_patterns)
    
    if has_entity:
        # Entity queries benefit from graph traversal (document relationships)
        return 0.3, 0.7
    if ambiguity >= 0.5:
        # Ambiguous queries: balanced
        return 0.5, 0.5
    if intent == Intent.LEGAL_EDU:
        # Standard legal queries: vector-heavy (semantic matching)
        return 0.8, 0.2
    return 0.8, 0.2  # Default


def _should_rerank(confidence: float, ambiguity: float, intent=None) -> bool:
    """Skip reranking for non-retrieval intents to save cost and latency.
    
    Reranking is only useful for legal queries where precise clause
    identification matters. For chitchat, OOS, clarify, etc. the
    vector+graph fusion score is sufficient.
    """
    if intent in (Intent.NON_LEGAL, Intent.CHITCHAT, Intent.OUT_OF_SCOPE, Intent.CLARIFY):
        return False
    return True


# ---------------------------------------------------------------------------
# PipelineConfigBuilder (Task 2)
# ---------------------------------------------------------------------------

class PipelineConfigBuilder:
    """Builds a GraphRAGConfig tailored to a specific query.

    Pipeline:
        1. Normalize query
        2. Route query → intent, confidence, ambiguity
        3. FAQ check (score > 0.85 → shortcut)
        4. Light probe (hybrid search limit=5 to check knowledge density)
        5. Build config based on scores
    """

    FAQ_SHORTCUT_THRESHOLD = FAQ_SHORTCUT_THRESHOLD
    LIGHT_PROBE_LIMIT = 5

    def __init__(
        self,
        router: Optional[SemanticRouter] = None,
        rewriter: Optional[QueryRewriter] = None,
        filter_extractor: Optional[QueryFilterExtractor] = None,
        filter_gate: Optional[QueryFilterGate] = None,
        filter_builder: Optional[QdrantFilterBuilder] = None,
        faq_store: Optional[FAQStore] = None,
        vector_store: Optional[QdrantStore] = None,
    ):
        self.router = router or get_semantic_router()
        self.rewriter = rewriter or QueryRewriter()
        self.filter_extractor = filter_extractor or QueryFilterExtractor()
        self.filter_gate = filter_gate or QueryFilterGate()
        self.filter_builder = filter_builder or QdrantFilterBuilder()
        self.faq_store = faq_store or FAQStore()
        self.vector_store = vector_store or QdrantStore()

    def build_config(
        self,
        query: str,
        limit: int = 5,
        pre_routed: dict = None,
    ) -> GraphRAGConfig:
        """Build a GraphRAGConfig optimized for the given query.

        Args:
            query: Raw user query string.
            limit: Number of results to return (output_limit).
            pre_routed: Dictionary containing pre-routed intent, confidence, ambiguity.

        Returns:
            GraphRAGConfig with parameters tuned to query characteristics.
        """
        routing_start = time.perf_counter()

        # Step 1: Normalize query
        normalized = self.rewriter.normalize_query(query)

        # Step 2: Route → intent, confidence, ambiguity
        if pre_routed is not None:
            intent = pre_routed["intent"]
            confidence = pre_routed["confidence"]
            ambiguity = pre_routed["ambiguity"]
        else:
            intent, confidence, ambiguity = self.router.route(normalized)

        # Step 3: FAQ check (shortcut path)
        faq_result = self._check_faq(normalized)
        if faq_result is not None:
            logger.info(f"FAQ_SHORTCUT score={faq_result['score']}")
            routing_ms = round((time.perf_counter() - routing_start) * 1000, 2)
            try:
                from src.core.tracing import get_current_span
                span = get_current_span()
                if span is not None:
                    span.update(metadata={
                        "routing_ms": routing_ms,
                        "intent": "faq_shortcut",
                        "faq_score": faq_result["score"],
                    })
            except Exception:
                pass
            # Return config with FAQ shortcut flag and answer
            return GraphRAGConfig(
                use_vector=False,
                use_graph=False,
                is_faq_shortcut=True,
                faq_answer=faq_result["answer"],
            )

        # Step 4: Extract metadata filter
        extracted = self.filter_extractor.extract(normalized)
        gate_state = self.filter_gate.decide(extracted)
        metadata_filter = self.filter_builder.build(
            extracted, soft=(gate_state == GateState.SOFT)
        )
        logger.info(f"metadata_gate state={gate_state.value} filter={'soft' if gate_state == GateState.SOFT else 'hard' if gate_state == GateState.PASS else 'none'}")

        # Step 5: Light probe bypassed to avoid double embedding generation & Qdrant query overhead
        probe_result = 0.0

        routing_ms = round((time.perf_counter() - routing_start) * 1000, 2)

        # Step 6: Build config based on all signals
        config = self._assemble_config(
            intent=intent,
            confidence=confidence,
            ambiguity=ambiguity,
            metadata_filter=metadata_filter,
            extracted=extracted,
            probe_density=probe_result,
            output_limit=limit,
            query=query,
            normalized_query=normalized,
        )

        # Inject routing metadata into Langfuse span
        try:
            from src.core.tracing import get_current_span
            span = get_current_span()
            if span is not None:
                span.update(metadata={
                    "routing_ms": routing_ms,
                    "intent": intent.value,
                    "confidence": confidence,
                    "ambiguity": ambiguity,
                    "use_graph": config.use_graph,
                    "use_relationships": config.use_relationships,
                    "use_rerank": config.use_rerank,
                    "qdrant_top_k": config.qdrant_top_k,
                    "graph_limit": config.graph_limit,
                })
        except Exception:
            pass

        return config

    def _check_faq(self, query: str) -> Optional[dict]:
        """Check FAQ store for high-confidence match.

        Returns:
            dict with answer/score if FAQ score > FAQ_SHORTCUT_THRESHOLD, else None.
        """
        try:
            answer, score = self.faq_store.lookup(query)
            if answer and score >= self.FAQ_SHORTCUT_THRESHOLD:
                return {"answer": answer, "score": score}
        except Exception as e:
            logger.warning(f"faq_check_error error={e}")
        return None

    def _light_probe(
        self, query: str, metadata_filter=None
    ) -> float:
        """Run a lightweight vector search to gauge knowledge density.

        Returns:
            float: Number of results found (0 to LIGHT_PROBE_LIMIT).
        """
        try:
            query_vec = self.embedder_for_probe(query)
            response = self.vector_store.client.query_points(
                collection_name=self.vector_store.collection_name,
                query=query_vec,
                limit=self.LIGHT_PROBE_LIMIT,
                query_filter=metadata_filter,
            )
            return float(len(response.points)) if response.points else 0.0
        except Exception as e:
            logger.warning(f"light_probe_error error={e}")
            return 0.0

    @staticmethod
    def embedder_for_probe(query: str):
        """Get embedding for light probe. Lazily imports to avoid circular deps."""
        from src.services.embedder import Embedder
        return Embedder().embed_query(query)

    def _assemble_config(
        self,
        intent: Intent,
        confidence: float,
        ambiguity: float,
        metadata_filter,
        extracted: dict = None,
        probe_density: float = 0.0,
        output_limit: int = 5,
        query: str = "",
        normalized_query: str = "",
    ) -> GraphRAGConfig:
        """Assemble final GraphRAGConfig from query features.

        Applies decision functions to determine:
        - Whether to use graph search
        - Dynamic top-K for vector search
        - Dynamic graph limit
        - Whether to rerank
        """
        use_graph = _should_use_graph(confidence, ambiguity, intent)
        top_k = _dynamic_top_k(ambiguity, confidence, intent)
        graph_limit = _dynamic_graph_limit(intent, ambiguity)
        use_rerank = _should_rerank(confidence, ambiguity, intent)

        # Check for strong metadata signals early
        has_strong_metadata = extracted and any(
            extracted.get(k) for k in ("scope", "doc_type", "doc_id")
        )

        # Adjust graph depth based on ambiguity
        graph_depth = 2 if ambiguity >= 0.5 else 1

        # Enable relationships for legal queries with structural keywords
        use_relationships = _should_use_relationships(intent, ambiguity, query)

        # Override: enable graph for strong metadata signals even if intent is non_legal
        if has_strong_metadata and not use_graph:
            use_graph = True
            use_relationships = True

        # Enable temporal if metadata suggests a date context
        use_temporal = False  # Can be extended based on temporal keyword detection

        # Disable retrieval entirely for non-retrieval intents. Ambiguous legal
        # queries still get a lightweight retrieval pass so the agent has
        # evidence to clarify or answer broadly.
        # Override: if metadata filter has strong signals (scope, doc_type, doc_id),
        # always enable retrieval — province/doc signals are strong legal indicators.
        use_vector = True
        if intent in (Intent.NON_LEGAL, Intent.CHITCHAT, Intent.OUT_OF_SCOPE, Intent.CLARIFY):
            if not has_strong_metadata:
                use_vector = False
                use_graph = False

        vector_weight, graph_weight = _dynamic_weights(intent, query, ambiguity)

        # Dynamic rerank input limit: cap at 25 candidates.
        # RRF fusion already ranks candidates by relevance; reranker only needs
        # to refine the top pool. Sending 40 candidates is wasteful (API cost + latency).
        rerank_input_limit = min(25, top_k + graph_limit)

        # Dynamic MMR per-document limit based on ambiguity
        mmr_per_doc_limit = 5 if ambiguity >= 0.5 else 3

        # Synonym expansion disabled — causes BM25 noise that reduces recall.
        # Infrastructure kept for future tuning with more targeted expansion.
        expanded_query = None

        # Lightweight paraphrase expansion disabled — paraphrase quality unstable.
        paraphrases = []
        use_paraphrase_expansion = False

        config = GraphRAGConfig(
            use_vector=use_vector,
            use_graph=use_graph,
            use_relationships=use_relationships,
            graph_depth=graph_depth,
            graph_limit=graph_limit,
            qdrant_top_k=top_k,
            output_limit=output_limit,
            rerank_input_limit=rerank_input_limit,
            mmr_per_doc_limit=mmr_per_doc_limit,
            expanded_query=expanded_query,
            paraphrases=paraphrases,
            use_paraphrase_expansion=use_paraphrase_expansion,
            use_rerank=use_rerank,
            use_temporal=use_temporal,
            use_cache=True,
            metadata_filter=metadata_filter,
            vector_weight=vector_weight,
            graph_weight=graph_weight,
        )

        logger.debug(f"config_built intent={intent.value} confidence={confidence} ambiguity={ambiguity} use_graph={use_graph} top_k={top_k} graph_limit={graph_limit} use_rerank={use_rerank} output_limit={output_limit} expanded={expanded_query is not None} paraphrases={len(paraphrases)}")

        return config
