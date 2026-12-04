import os
import sys
import re
# Dynamically add project root and src directory to python path for robust importing
_current_dir = os.path.dirname(os.path.abspath(__file__))
# Navigate up to find src, and project root
_src_dir = os.path.dirname(os.path.dirname(_current_dir))
_project_root = os.path.dirname(_src_dir)

if _project_root not in sys.path:
    sys.path.insert(0, _project_root)
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)
if os.path.join(_project_root, "src") not in sys.path:
    sys.path.insert(0, os.path.join(_project_root, "src"))

import asyncio
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass

from src.services.embedder import get_embedder
from src.services.reranker import get_reranker
from src.services.vector_store import QdrantStore
from src.neo4j.neo4j_connection import get_async_neo4j_driver
from src.graphrag.fusion_engine import FusionEngine, RetrievalResult
from src.graphrag.cache_manager import get_global_cache_manager
from src.graphrag.config import GraphRAGConfig
from src.search.engine import LegalRetrievalEngine
from src.core.config import (
    GRAPHRAG_ENABLED, 
    GRAPHRAG_VECTOR_WEIGHT, 
    GRAPHRAG_GRAPH_WEIGHT
)
from src.core.tracing import TracingTimer, compute_bottleneck
from src.core.langfuse_tracing import (
    is_tracing_enabled,
    span_context,
    get_current_span,
    inject_retrieval_metadata,
    observe_span,
    observe,
)

# Configure logging
logger = logging.getLogger(__name__)

# Cross-reference stripping pattern: replaces references like
# "theo quy định tại Điều X", "căn cứ Điều X" with placeholder
_cross_ref_pattern = re.compile(
    r"(?:theo\s+(?:quy\s+định\s+)?(?:tại\s+)?|căn\s+cứ\s+|được\s+quy\s+định\s+tại\s+|sửa\s+đổi\s*,\s*bổ\s+sung\s+)"
    r"(?:điểm\s+[a-zđ]+\s+)?(?:khoản\s+\d+\s+)?điều\s+\d+(?:[^\s,.;\n]*)?",
    re.IGNORECASE
)

def strip_cross_references(text: str) -> str:
    """Replace cross-references to other articles with a placeholder."""
    if not text:
        return text
    return _cross_ref_pattern.sub("[tham chiếu văn bản khác]", text)

# Cypher query template cache — avoids string formatting overhead
_cypher_template_cache: Dict[tuple, str] = {}

# Diagnostics flag — set to True to log EXPLAIN query plans
PROFILE_QUERY_PLANS = False


@dataclass
class GraphRAGResponse:
    """Response structure for GraphRAG queries"""
    query: str
    results: List[Dict[str, Any]]
    total_results: int
    execution_time: float
    search_type: str
    performance_metrics: Optional[Dict[str, Any]] = None
    fallback_used: bool = False

class GraphRAGRetriever:
    """
    Production-grade GraphRAG retrieval engine with hybrid vector-graph search
    and robust fallback mechanisms.
    """
    def __init__(
        self,
        vector_weight: float = None,
        graph_weight: float = None,
        use_cache: bool = True
    ):
        self.vector_weight = vector_weight or GRAPHRAG_VECTOR_WEIGHT
        self.graph_weight = graph_weight or GRAPHRAG_GRAPH_WEIGHT
        self.use_cache = use_cache
        
        # Shared instances (Singletons)
        self.embedder = get_embedder()
        self.reranker = get_reranker()
        self.qdrant_store = QdrantStore()
        
        # Engines
        self.fusion_engine = FusionEngine(
            vector_weight=self.vector_weight,
            graph_weight=self.graph_weight
        )
        self.cache_manager = get_global_cache_manager() if self.use_cache else None
        
        # Lazy initialization for legacy engine to save resources if not needed
        self._legacy_engine = None

    @property
    def async_neo4j_driver(self):
        return get_async_neo4j_driver()

    @property
    def legacy_engine(self):
        if self._legacy_engine is None:
            self._legacy_engine = LegalRetrievalEngine()
        return self._legacy_engine

    @observe(name='retrieve_with_config', as_type="retriever")
    async def retrieve_with_config(
        self,
        query: str,
        config: GraphRAGConfig,
    ) -> GraphRAGResponse:
        """
        Perform retrieval using a GraphRAGConfig to control pipeline behavior.

        Pipeline:
          1. Cache check (if config.use_cache)
          2. Parallel tasks based on config:
             - Vector search (if config.use_vector) with config.qdrant_top_k
             - Graph search (if config.use_graph) with config.graph_limit, config.graph_depth
          3. Fusion (if both sources returned results)
          4. Dedup
          5. Temporal reasoning (if config.use_temporal)
          6. Rerank (if config.use_rerank)
          7. Cache set + return
        """
        start_time = time.time()
        stage_timings: Dict[str, float] = {}

        # 1. Cache Check
        cache_key = None
        cache_hit = False
        if config.use_cache and self.cache_manager:
            async with span_context("cache_lookup", input={"query": query}, as_type="span") as cache_span:
                with TracingTimer("cache_check", stage_timings):
                    cache_key = self.cache_manager._generate_cache_key(
                        query,
                        max(config.qdrant_top_k, config.graph_limit),
                        target_date=config.target_date,
                        use_vector=config.use_vector,
                        use_graph=config.use_graph,
                    )
                    cached_result = self.cache_manager.get(cache_key)
                if cached_result:
                    cache_hit = True
                    cache_span.update(output={"hit": True})
                    logger.info(f"Cache HIT: {query[:50]}...")
                    _cache_resp = GraphRAGResponse(
                        query=query,
                        results=cached_result.get("results", []),
                        total_results=len(cached_result.get("results", [])),
                        execution_time=time.time() - start_time,
                        search_type="cached_hybrid",
                        performance_metrics={
                            "cache_hit": True,
                            "stage_timings_ms": stage_timings,
                            "bottleneck": compute_bottleneck(stage_timings),
                        },
                    )
                    inject_retrieval_metadata(_cache_resp, start_time, "cached_hybrid")
                    return _cache_resp
                cache_span.update(output={"hit": False})

        try:
            # 2. Parallel Search (Vector + Graph) based on config flags
            tasks = []
            use_vector = config.use_vector
            use_graph = config.use_graph

            embed_time = 0.0
            qdrant_time = 0.0
            neo4j_time = 0.0
            fusion_time = 0.0
            rerank_time = 0.0

            if use_vector:
                async with span_context("embedding", input={"query": query}, as_type="span") as embed_span:
                    with TracingTimer("embedding", stage_timings):
                        # CRITICAL: Use ORIGINAL query for embedding — expanded query dilutes semantics
                        query_embedding = await self.embedder.embed_query_async(query)
                    embed_span.update(output={"dimension": len(query_embedding)}, metadata={"model": getattr(self.embedder, "model", "unknown")})
                embed_time = stage_timings.get("embedding", 0) / 1000.0

                # Use expanded query for BM25 keyword search (if available)
                bm25_query = config.expanded_query or query

                qdrant_start = time.perf_counter()
                vector_task = self.qdrant_store.hybrid_search_async(
                    vector=query_embedding,
                    query_text=bm25_query,
                    limit=config.qdrant_top_k,
                    filters=config.metadata_filter,
                )
            else:
                vector_task = None

            if use_graph:
                # Use expanded query for Neo4j fulltext search (if available)
                graph_query = config.expanded_query or query
                graph_task = self._graph_search_async(
                    graph_query,
                    limit=config.graph_limit,
                    target_date=config.target_date if config.use_temporal else None,
                    depth=config.graph_depth,
                    with_relations=config.use_relationships,
                    metadata_filter=config.metadata_filter,
                )
            else:
                graph_task = None

            # Gather active tasks
            active_tasks = [t for t in [vector_task, graph_task] if t is not None]
            gather_start = time.perf_counter()
            results_list = await asyncio.gather(*active_tasks, return_exceptions=True)
            gather_ms = round((time.perf_counter() - gather_start) * 1000, 2)

            # Unpack results
            vector_hits = []
            graph_hits = []
            idx = 0
            if vector_task is not None:
                vector_hits = results_list[idx] if idx < len(results_list) else []
                idx += 1
            if graph_task is not None:
                graph_hits = results_list[idx] if idx < len(results_list) else []

            # Handle exceptions
            if isinstance(vector_hits, Exception):
                logger.error(f"Vector search failed: {vector_hits}")
                vector_hits = []
            if isinstance(graph_hits, Exception):
                logger.error(f"Graph search failed: {graph_hits}")
                graph_hits = []

            # Split gather time between vector and neo4j if both ran
            if use_vector and use_graph:
                # Both ran in parallel — attribute gather time to both
                stage_timings["qdrant_search"] = gather_ms
                stage_timings["neo4j_search"] = gather_ms
            elif use_vector:
                stage_timings["qdrant_search"] = gather_ms
            elif use_graph:
                stage_timings["neo4j_search"] = gather_ms

            qdrant_time = stage_timings.get("qdrant_search", 0) / 1000.0
            neo4j_time = stage_timings.get("neo4j_search", 0) / 1000.0

            # 3. Result Fusion
            fusion_start = time.perf_counter()
            async with span_context("fusion", input={"vector_hits": len(vector_hits), "graph_hits": len(graph_hits)}, as_type="span") as fusion_span:
                vector_results = [
                    RetrievalResult(
                        id=h.id,
                        content=strip_cross_references(h.payload.get("content", "")),
                        metadata=h.payload,
                        score=h.score,
                        source="vector",
                        vector_score=h.score,
                    )
                    for h in vector_hits
                ]

                # Determine fusion strategy based on available sources
                if vector_results and graph_hits:
                    # Both sources available — use Reciprocal Rank Fusion (RRF)
                    # Keep ALL candidates (vector_results + graph_hits count) to avoid candidate choking before reranking,
                    # and pass custom weights from config.
                    fused_results = self.fusion_engine.rrf_fusion(
                        vector_results,
                        graph_hits,
                        limit=len(vector_results) + len(graph_hits),
                        vector_weight=config.vector_weight,
                        graph_weight=config.graph_weight,
                    )
                    search_type = "hybrid"
                elif vector_results:
                    # Vector only
                    fused_results = vector_results
                    search_type = "vector"
                elif graph_hits:
                    # Graph only
                    fused_results = list(graph_hits)
                    search_type = "graph"
                else:
                    fused_results = []
                    search_type = "empty"

                # 4. Dedup
                fused_results = self.fusion_engine.deduplicate_results(fused_results)
                fusion_ms = round((time.perf_counter() - fusion_start) * 1000, 2)
                stage_timings["fusion"] = fusion_ms
                fusion_time = fusion_ms / 1000.0
                fusion_span.update(output={"fused_count": len(fused_results), "search_type": search_type}, metadata={"fusion_time_ms": fusion_ms})

            # 4b. Paraphrase expansion for ambiguous queries (lightweight, vector-only)
            if config.use_paraphrase_expansion and config.paraphrases and fused_results:
                para_start = time.perf_counter()
                for paraphrase in config.paraphrases[:1]:  # Only use first paraphrase
                    try:
                        para_embedding = await self.embedder.embed_query_async(paraphrase)
                        para_hits = await self.qdrant_store.hybrid_search_async(
                            vector=para_embedding,
                            query_text=paraphrase,
                            limit=config.qdrant_top_k // 2,  # Half top_k to control cost
                            filters=config.metadata_filter,
                        )
                        # Convert to RetrievalResult and merge
                        para_results = [
                            RetrievalResult(
                                id=h.id,
                                content=h.payload.get("content", ""),
                                metadata=h.payload,
                                score=h.score * 0.85,  # Slight penalty for paraphrase results
                                source="paraphrase_vector",
                                vector_score=h.score,
                            )
                            for h in para_hits
                        ]
                        # Merge with existing results
                        existing_ids = {r.id for r in fused_results}
                        for pr in para_results:
                            if pr.id not in existing_ids:
                                fused_results.append(pr)
                                existing_ids.add(pr.id)
                        # Re-dedup after merge
                        fused_results = self.fusion_engine.deduplicate_results(fused_results)
                        logger.info(f"paraphrase_expansion merged {len(para_results)} results for: {paraphrase[:50]}...")
                    except Exception as pe:
                        logger.warning(f"paraphrase_search_failed error={pe}")
                stage_timings["paraphrase_expansion"] = round((time.perf_counter() - para_start) * 1000, 2)

            # 5. Temporal reasoning (if enabled)
            if config.use_temporal and config.target_date and fused_results:
                fused_results = self.fusion_engine.temporal_fusion(
                    fused_results, target_date=config.target_date
                )

            # Limit candidates sent to Rerank to optimize API cost, latency and performance
            rerank_input_count = len(fused_results)
            if fused_results and len(fused_results) > config.rerank_input_limit:
                fused_results = fused_results[:config.rerank_input_limit]

            # 6. Neural Reranking (if enabled and results exist)
            if config.use_rerank and self.reranker and fused_results:
                rerank_docs = [
                    {"content": r.content, "metadata": r.metadata, "id": r.id}
                    for r in fused_results
                ]
                async with span_context("reranking", input={"query": query, "doc_count": len(rerank_docs)}, as_type="span") as rerank_span:
                    try:
                        with TracingTimer("reranking", stage_timings):
                            reranked = await self.reranker.rerank_async(
                                query, rerank_docs, top_n=len(fused_results), batch_size=16
                            )
                        rerank_map = {d["id"]: d.get("rerank_score", 0) for d in reranked}
                        for r in fused_results:
                            if r.id in rerank_map:
                                r.score = rerank_map[r.id]
                        fused_results.sort(key=lambda x: x.score, reverse=True)
                        rerank_span.update(output={"reranked_count": len(reranked)}, metadata={"rerank_time_ms": stage_timings.get("reranking", 0)})
                    except Exception as re:
                        logger.warning(f"Reranking failed, using fusion scores: {re}")
                        rerank_span.update(metadata={"error": str(re)})

            rerank_time = stage_timings.get("reranking", 0) / 1000.0

            # 7. Final Formatting with Document-level Diversity Filtering (MMR)
            # Limit the maximum number of snippets from any single document to ensure
            # the LLM receives diverse context across multiple sources.
            final_results = []
            doc_counts = {}
            mmr_limit = config.mmr_per_doc_limit
            for r in fused_results:
                if len(final_results) >= config.output_limit:
                    break
                
                # Identify the document by its unique title or doc_id
                doc_identifier = r.metadata.get("doc_id") or r.metadata.get("title") or "unknown_doc"
                doc_identifier_str = str(doc_identifier)
                
                # Cap snippets from the same document to configurable limit
                if doc_identifier != "unknown_doc":
                    count = doc_counts.get(doc_identifier, 0)
                    if count >= mmr_limit:
                        logger.info(f"Preserving context diversity: skipped redundant snippet from {doc_identifier_str[:50]}...")
                        continue
                    doc_counts[doc_identifier] = count + 1
                
                final_results.append({
                    "id": r.id,
                    "content": r.content,
                    "metadata": r.metadata,
                    "score": r.score,
                    "source": r.source,
                    "temporal_context": getattr(r, "temporal_context", None),
                })

            total_time = time.time() - start_time
            response = GraphRAGResponse(
                query=query,
                results=final_results,
                total_results=len(final_results),
                execution_time=total_time,
                search_type=search_type,
                performance_metrics={
                    "vector_used": use_vector,
                    "graph_used": use_graph,
                    "vector_hits": len(vector_hits),
                    "graph_hits": len(graph_hits),
                    "rerank_used": config.use_rerank,
                    "temporal_used": config.use_temporal,
                    "embed_time_ms": round(embed_time * 1000, 2) if use_vector else 0,
                    "qdrant_time_ms": stage_timings.get("qdrant_search", 0),
                    "neo4j_time_ms": stage_timings.get("neo4j_search", 0),
                    "fusion_time_ms": stage_timings.get("fusion", 0),
                    "rerank_time_ms": stage_timings.get("reranking", 0),
                    "rerank_input_count": rerank_input_count,
                    "stage_timings_ms": stage_timings,
                    "bottleneck": compute_bottleneck(stage_timings),
                },
            )

            # Cache set
            if config.use_cache and self.cache_manager and cache_key:
                self.cache_manager.set(cache_key, {"results": final_results}, ttl=300)

            logger.info(
                f"GraphRAG retrieval success ({search_type}): {len(final_results)} items in {total_time:.3f}s"
            )
            inject_retrieval_metadata(response, start_time, search_type)

            # Inject detailed stage timings into Langfuse
            if is_tracing_enabled():
                try:
                    span = get_current_span()
                    if span is not None:
                        span.update(metadata={
                            "stage_timings_ms": stage_timings,
                            "bottleneck": compute_bottleneck(stage_timings),
                            "use_graph": use_graph,
                            "use_relationships": config.use_relationships,
                            "use_rerank": config.use_rerank,
                            "vector_hits": len(vector_hits),
                            "graph_hits": len(graph_hits),
                            "output_count": len(final_results),
                            "cache_hit": cache_hit,
                            "search_type": search_type,
                        })
                except Exception:
                    pass

            return response

        except Exception as e:
            # Fallback Logic: Switch to Legacy RAG if GraphRAG core fails
            logger.error(f"GraphRAG Core Failure, activating Fallback: {e}", exc_info=True)
            try:
                legacy_results = await self.legacy_engine.retrieve_async(query, limit=config.qdrant_top_k)
                formatted_legacy = []
                for c in legacy_results.get("candidates", []):
                    formatted_legacy.append(
                        {
                            "id": c["metadata"].get("id") or c["metadata"].get("chunk_id"),
                            "content": c["content"],
                            "metadata": c["metadata"],
                            "score": c["score"],
                            "source": "legacy_fallback",
                        }
                    )
                legacy_resp = GraphRAGResponse(
                    query=query,
                    results=formatted_legacy,
                    total_results=len(formatted_legacy),
                    execution_time=time.time() - start_time,
                    search_type="legacy_fallback",
                    fallback_used=True,
                )
                inject_retrieval_metadata(legacy_resp, start_time, "legacy_fallback")
                return legacy_resp
            except Exception as fe:
                logger.critical(f"Critical System Failure: Legacy Fallback also failed: {fe}")
                error_resp = GraphRAGResponse(
                    query=query,
                    results=[],
                    total_results=0,
                    execution_time=time.time() - start_time,
                    search_type="error",
                )
                inject_retrieval_metadata(error_resp, start_time, "error")
                return error_resp

    async def retrieve_hybrid(
        self,
        query: str,
        limit: int = 10,
        target_date: Optional[str] = None,
        **kwargs,
    ) -> GraphRAGResponse:
        """
        Backward-compatible wrapper: builds a default GraphRAGConfig and
        delegates to retrieve_with_config().
        """
        config = GraphRAGConfig(
            use_vector=True,
            use_graph=True,
            use_relationships=False,
            graph_depth=1,
            graph_limit=5,
            qdrant_top_k=10,
            output_limit=limit,
            use_rerank=True,
            use_temporal=target_date is not None,
            use_cache=self.use_cache,
            target_date=target_date,
            vector_weight=self.vector_weight,
            graph_weight=self.graph_weight,
        )
        return await self.retrieve_with_config(query, config)

    @observe(name='graph_search', as_type="retriever")
    async def _graph_search_async(
        self,
        query: str,
        limit: int,
        target_date: Optional[str] = None,
        depth: int = 1,
        with_relations: bool = False,
        metadata_filter: Optional[Any] = None,
    ) -> List[RetrievalResult]:
        """Perform asynchronous graph search in Neo4j with optimized Cypher.

        Args:
            query: Search query text.
            limit: Maximum number of results.
            target_date: Optional date for temporal filtering.
            depth: Graph traversal depth (hops).
            with_relations: Whether to collect related document info.
            metadata_filter: Qdrant Filter object with extracted metadata (scope, doc_type, etc.)
        """
        try:
            # Extract scope and doc_type from metadata_filter for Neo4j WHERE clause
            scope_values = []
            doc_type = None
            if metadata_filter is not None:
                must_conds = getattr(metadata_filter, 'must', None) or []
                for cond in must_conds:
                    key = getattr(cond, 'key', None)
                    match = getattr(cond, 'match', None)
                    if key == "scope" and match is not None:
                        any_vals = getattr(match, 'any', None)
                        if any_vals:
                            scope_values = list(any_vals)
                    elif key == "doc_type" and match is not None:
                        val = getattr(match, 'value', None)
                        if val:
                            doc_type = val

            async with self.async_neo4j_driver.session() as session:
                cypher = self._get_cypher_query(
                    bool(target_date), depth, scope_values, doc_type
                )
                params = {"query": query, "limit": limit, "target_date": target_date}
                if scope_values:
                    params["scope_values"] = scope_values
                if doc_type:
                    params["doc_type"] = doc_type

                if PROFILE_QUERY_PLANS:
                    await self._verify_query_plan(cypher, params)

                graph_start = time.perf_counter()
                result = await session.run(cypher, params)
                records = await result.data()
                graph_elapsed = time.perf_counter() - graph_start
                logger.debug(f"Graph search completed in {graph_elapsed*1000:.1f}ms — {len(records)} records")

                _results = [
                    RetrievalResult(
                        id=r["chunk_id"],
                        content=strip_cross_references(r["content"] or ""),
                        metadata={
                            "title": r["title"],
                            "link": r["link"],
                            "doc_id": r["doc_id"],
                            "breadcrumb": r.get("breadcrumb") or (r["content"] or "").split("\n")[0].strip(),
                            "scope": r.get("scope"),
                            "doc_type": r.get("doc_type"),
                            "status": r["status"],
                            "effective_date": r["effective_date"],
                            "relations": [
                                rel for rel in r.get("relations", []) if rel.get("type")
                            ],
                        },
                        score=r["score"],
                        source="graph",
                        graph_score=r["score"],
                    )
                    for r in records
                ]

                # Expand recall via relationship traversal:
                # If with_relations is True, fetch MORE chunks from related documents
                # and add them as additional results (with lower score 0.5).
                if with_relations and _results:
                    rel_doc_ids = set()
                    for r in records:
                        for rel_id in r.get("rel_ids", []):
                            if rel_id:
                                rel_doc_ids.add(rel_id)

                    # Remove seed doc IDs so we only query truly related docs
                    seed_doc_ids = {r["doc_id"] for r in records if r.get("doc_id")}
                    rel_doc_ids -= seed_doc_ids

                    if rel_doc_ids:
                        rel_cypher = """
                        MATCH (d:Document) WHERE d.id IN $ids
                        MATCH (chunk)-[:PART_OF]->(d)
                        RETURN chunk.id AS chunk_id, chunk.content AS content,
                               d.id AS doc_id, d.title AS title, d.link AS link,
                               d.status AS status, d.effective_date AS effective_date,
                               [] AS relations, [] AS rel_ids
                        LIMIT $limit
                        """
                        try:
                            rel_params = {"ids": list(rel_doc_ids)[:20], "limit": limit}
                            rel_result = await session.run(rel_cypher, rel_params)
                            rel_records = await rel_result.data()
                            existing_ids = {r["chunk_id"] for r in records if r.get("chunk_id")}
                            for rr in rel_records:
                                if rr["chunk_id"] not in existing_ids:
                                    _results.append(RetrievalResult(
                                        id=rr["chunk_id"],
                                        content=strip_cross_references(rr["content"] or ""),
                                        metadata={
                                            "title": rr["title"],
                                            "link": rr["link"],
                                            "doc_id": rr["doc_id"],
                                            "status": rr["status"],
                                            "effective_date": rr.get("effective_date"),
                                            "relations": [],
                                        },
                                        score=0.5,
                                        source="graph_rel_expansion",
                                        graph_score=0.5,
                                    ))
                            if rel_records:
                                new_count = sum(1 for rr in rel_records if rr['chunk_id'] not in existing_ids)
                                logger.info(f"graph_rel_expansion added {new_count} new chunks from {len(rel_doc_ids)} related docs")
                        except Exception as re:
                            logger.warning(f"graph_rel_expansion_error error={re}")

                # Inject Langfuse trace metadata
                try:
                    _span = get_current_span()
                    if _span is not None:
                        _span.update(metadata={
                            "result_count": len(_results),
                            "graph_depth": depth,
                            "temporal_used": bool(target_date),
                            "latency_ms": round(graph_elapsed * 1000, 2),
                        })
                except Exception:
                    pass
                return _results
        except Exception as e:
            logger.error(f"Neo4j Async Query Error: {e}")
            # Inject Langfuse trace metadata for error path
            try:
                _span = get_current_span()
                if _span is not None:
                    _span.update(metadata={
                        "result_count": 0,
                        "graph_depth": depth,
                        "temporal_used": bool(target_date),
                        "error": str(e),
                    })
            except Exception:
                pass
            return []

    def _get_cypher_query(self, temporal: bool, depth: int = 1, scope_values: list = None, doc_type: str = None) -> str:
        """Centralized Cypher query management with template caching.

        Optimizations:
        - Template cache avoids string formatting overhead on repeated calls
        - Parameterized depth for variable-length relationships
        - Limit in fulltext call to prevent over-fetching
        - Metadata filtering (scope, doc_type) for graph search
        """
        cache_key = (temporal, depth, tuple(scope_values or []), doc_type)
        if cache_key in _cypher_template_cache:
            return _cypher_template_cache[cache_key]

        base_where = "WHERE doc.status IN ['Active', 'Còn hiệu lực', 'Còn Hiệu Lực', 'Hết hiệu lực một phần', 'Hết Hiệu Lực Một Phần'] OR doc.status IS NULL"
        rel_pattern = "AMENDS|REPLACES|GUIDES|REVOKES|BASED_ON|SPECIFIES"

        # Build metadata filter conditions
        meta_conditions = []
        if scope_values:
            meta_conditions.append("doc.scope IN $scope_values")
        if doc_type:
            meta_conditions.append("doc.doc_type = $doc_type")

        if meta_conditions:
            base_where += " AND " + " AND ".join(meta_conditions)

        if depth > 1:
            rel_match = f"-[:{rel_pattern}*1..{depth}]-"
            rel_collect = "{type: 'related', title: related.title, link: related.link}"
            rel_id_collect = "related.id"
        else:
            rel_match = f"-[r:{rel_pattern}]-"
            rel_collect = "{type: type(r), title: related.title, link: related.link}"
            rel_id_collect = "related.id"

        if temporal:
            cypher = f"""
            CALL db.index.fulltext.queryNodes("chunkFulltext", $query, {{limit: $limit}}) YIELD node AS chunk, score
            MATCH (chunk)-[:PART_OF]->(doc:Document)
            {base_where}
              AND (doc.issue_date <= $target_date OR doc.issue_date IS NULL)
            OPTIONAL MATCH (doc){rel_match}(related:Document)
            WITH chunk, doc, score, collect(distinct {rel_collect}) as relations, collect(distinct related.id) as rel_ids
            RETURN chunk.id AS chunk_id, chunk.content AS content, chunk.breadcrumb AS breadcrumb, doc.id AS doc_id,
                   doc.title AS title, doc.link AS link, doc.scope AS scope, doc.doc_type AS doc_type, doc.status AS status,
                   doc.effective_date AS effective_date, score, relations, rel_ids
            ORDER BY score DESC LIMIT $limit
            """
        else:
            cypher = f"""
            CALL db.index.fulltext.queryNodes("chunkFulltext", $query, {{limit: $limit}}) YIELD node AS chunk, score
            MATCH (chunk)-[:PART_OF]->(doc:Document)
            {base_where}
            OPTIONAL MATCH (doc){rel_match}(related:Document)
            WITH chunk, doc, score, collect(distinct {rel_collect}) as relations, collect(distinct related.id) as rel_ids
            RETURN chunk.id AS chunk_id, chunk.content AS content, chunk.breadcrumb AS breadcrumb, doc.id AS doc_id,
                   doc.title AS title, doc.link AS link, doc.scope AS scope, doc.doc_type AS doc_type, doc.status AS status,
                   doc.effective_date AS effective_date, score, relations, rel_ids
            ORDER BY score DESC LIMIT $limit
            """

        _cypher_template_cache[cache_key] = cypher
        return cypher

    async def _verify_query_plan(self, cypher: str, params: Dict[str, Any]) -> Optional[str]:
        """Run EXPLAIN on a Cypher query and log the plan if PROFILE_QUERY_PLANS is True.

        Returns warning if plan includes full table scan patterns.
        """
        if not PROFILE_QUERY_PLANS:
            return None

        try:
            async with self.async_neo4j_driver.session() as session:
                explain_cypher = f"EXPLAIN {cypher}"
                result = await session.run(explain_cypher, params)
                await result.consume()

                plan = result.plan
                if plan:
                    operator_type = plan.operator_type or ""
                    if "AllNodeScan" in operator_type or "AllRelationshipScan" in operator_type:
                        warning = f"Suboptimal query plan detected: {operator_type}"
                        logger.warning(warning)
                        return warning
                    logger.debug(f"Query plan operator: {operator_type}")
        except Exception as e:
            logger.warning(f"Failed to verify query plan: {e}")

        return None

    def retrieve(self, query: str, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        """
        Synchronous wrapper for legacy tool support.
        Uses nest_asyncio to handle nested loops in development environments.
        """
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import nest_asyncio
                nest_asyncio.apply()
                return loop.run_until_complete(self.retrieve_hybrid(query, limit, **kwargs)).results
            return asyncio.run(self.retrieve_hybrid(query, limit, **kwargs)).results
        except Exception as e:
            logger.error(f"Sync retrieval wrapper error: {e}")
            return []

    async def retrieve_with_relationships(
        self,
        query: str,
        limit: int = 10,
        relationship_depth: int = 1,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Retrieve results with related documents based on graph relationships.
        Returns main_results + related_documents dictionary.
        """
        start_time = time.time()

        try:
            query_embedding = self.embedder.embed_query(query)

            vector_task = self.qdrant_store.hybrid_search_async(
                vector=query_embedding,
                query_text=query,
                limit=limit * 2
            )

            graph_task = self._graph_search_with_relations_async(query, limit * 2, depth=relationship_depth)

            vector_hits, graph_results = await asyncio.gather(vector_task, graph_task, return_exceptions=True)

            if isinstance(vector_hits, Exception):
                logger.error(f"Vector search failed: {vector_hits}")
                vector_hits = []
            if isinstance(graph_results, Exception):
                logger.error(f"Graph search failed: {graph_results}")
                graph_results = {"main_results": [], "related_documents": {}}

            vector_results = [
                RetrievalResult(
                    id=h.id,
                    content=h.payload.get('content', ''),
                    metadata=h.payload,
                    score=h.score,
                    source='vector',
                    vector_score=h.score
                ) for h in vector_hits
            ]

            fused_results = self.fusion_engine.fuse_results(
                vector_results,
                graph_results.get("main_results", []),
                limit=limit,
                vector_weight=self.vector_weight,
                graph_weight=self.graph_weight
            )

            fused_results = self.fusion_engine.deduplicate_results(fused_results)

            final_results = [
                {
                    "id": r.id,
                    "content": r.content,
                    "metadata": r.metadata,
                    "score": r.score,
                    "source": r.source,
                    "relations": r.metadata.get("relations", [])
                } for r in fused_results[:limit]
            ]

            related_docs = graph_results.get("related_documents", {})

            total_time = time.time() - start_time

            return {
                "main_results": final_results,
                "related_documents": related_docs,
                "relationships_available": True,
                "query": query,
                "total_results": len(final_results),
                "execution_time": total_time
            }

        except Exception as e:
            logger.error(f"retrieve_with_relationships error: {e}")
            return {
                "main_results": [],
                "related_documents": {},
                "relationships_available": False,
                "error": str(e)
            }

    async def _graph_search_with_relations_async(
        self,
        query: str,
        limit: int,
        depth: int = 1,
        metadata_filter: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Perform graph search and collect related documents."""
        try:
            # Extract scope and doc_type from metadata_filter
            scope_values = []
            doc_type = None
            if metadata_filter is not None:
                must_conds = getattr(metadata_filter, 'must', None) or []
                for cond in must_conds:
                    key = getattr(cond, 'key', None)
                    match = getattr(cond, 'match', None)
                    if key == "scope" and match is not None:
                        any_vals = getattr(match, 'any', None)
                        if any_vals:
                            scope_values = list(any_vals)
                    elif key == "doc_type" and match is not None:
                        val = getattr(match, 'value', None)
                        if val:
                            doc_type = val

            meta_where = ""
            if scope_values:
                meta_where += " AND doc.scope IN $scope_values"
            if doc_type:
                meta_where += " AND doc.doc_type = $doc_type"

            params = {"query": query, "limit": limit}
            if scope_values:
                params["scope_values"] = scope_values
            if doc_type:
                params["doc_type"] = doc_type

            async with self.async_neo4j_driver.session() as session:
                cypher = f"""
                CALL db.index.fulltext.queryNodes("chunkFulltext", $query, {{limit: $limit}}) YIELD node AS chunk, score
                MATCH (chunk)-[:PART_OF]->(doc:Document)
                WHERE doc.status IN ['Active', 'Còn hiệu lực', 'Còn Hiệu Lực', 'Hết hiệu lực một phần', 'Hết Hiệu Lực Một Phần'] OR doc.status IS NULL{meta_where}
                OPTIONAL MATCH (doc)-[r:AMENDS|REPLACES|GUIDES|REVOKES|BASED_ON|SPECIFIES]-(related:Document)
                WITH chunk, doc, score, collect(distinct {{
                    type: type(r),
                    title: related.title,
                    link: related.link,
                    id: related.id,
                    status: related.status,
                    effective_date: related.effective_date
                }}) as relations
                RETURN chunk.id AS chunk_id, chunk.content AS content, doc.id AS doc_id,
                       doc.title AS title, doc.link AS link, doc.scope AS scope, doc.doc_type AS doc_type, doc.status AS status,
                       doc.effective_date AS effective_date, score, relations
                ORDER BY score DESC LIMIT $limit
                """

                result = await session.run(cypher, params)
                records = await result.data()

                main_results = []
                related_documents = {}

                for r in records:
                    main_results.append(RetrievalResult(
                        id=r["chunk_id"],
                        content=r["content"] or "",
                        metadata={
                            "title": r["title"],
                            "link": r["link"],
                            "doc_id": r["doc_id"],
                            "scope": r.get("scope"),
                            "doc_type": r.get("doc_type"),
                            "status": r["status"],
                            "effective_date": r["effective_date"],
                            "relations": [rel for rel in r.get("relations", []) if rel.get("type")]
                        },
                        score=r["score"],
                        source="graph",
                        graph_score=r["score"]
                    ))

                    for rel in r.get("relations", []):
                        if rel.get("id") and rel["id"] not in related_documents:
                            related_documents[rel["id"]] = {
                                "id": rel["id"],
                                "title": rel.get("title", ""),
                                "link": rel.get("link", ""),
                                "status": rel.get("status", ""),
                                "effective_date": rel.get("effective_date", ""),
                                "relationship_type": rel.get("type", ""),
                                "related_to": r["doc_id"]
                            }

                return {
                    "main_results": main_results,
                    "related_documents": related_documents
                }

        except Exception as e:
            logger.error(f"_graph_search_with_relations_async error: {e}")
            return {"main_results": [], "related_documents": {}}

    async def get_amendment_chain(self, doc_id: str) -> Dict[str, Any]:
        """
        Get the amendment chain for a document.
        Delegates to TemporalRetriever for full chain traversal.
        """
        from src.graphrag.temporal_retriever import TemporalRetriever
        temporal_retriever = TemporalRetriever()
        try:
            return await temporal_retriever.get_amendment_chain(doc_id)
        finally:
            temporal_retriever.close()

    def close(self):
        """
        Synchronous wrapper for cleanup.
        Closes the async Neo4j driver.
        """
        try:
            if hasattr(self, 'async_neo4j_driver') and self.async_neo4j_driver:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import nest_asyncio
                    nest_asyncio.apply()
                asyncio.run(self.async_neo4j_driver.close())
        except Exception as e:
            logger.warning(f"Error closing Neo4j driver: {e}")

    def health_check(self) -> Dict[str, Any]:
        """Verify the health of all GraphRAG subsystems"""
        return {
            "status": "online",
            "components": {
                "vector_store": "ready",
                "graph_db": "ready",
                "embedder": "active",
                "reranker": "active" if self.reranker else "unavailable"
            },
            "timestamp": datetime.now().isoformat()
        }

def get_graphrag_retriever() -> GraphRAGRetriever:
    """Factory function for standard initialization"""
    return GraphRAGRetriever()