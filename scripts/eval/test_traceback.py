import asyncio
import traceback
from pathlib import Path
import sys

project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.config import GraphRAGConfig

async def main():
    retriever = GraphRAGRetriever()
    query = "Giáo viên mầm non hạng II cần có bao nhiêu năm công tác?"
    
    hybrid_config = GraphRAGConfig(
        use_vector=True,
        use_graph=True,
        qdrant_top_k=50,
        graph_limit=50,
        graph_depth=2,
        output_limit=15,
        use_rerank=True,
        use_cache=False,
    )
    
    try:
        # Let's run retrieve_with_config but catch the exception and print traceback
        start_time = asyncio.get_event_loop().time()
        
        # We manually inline retrieve_with_config logic to find where it fails
        use_vector = hybrid_config.use_vector
        use_graph = hybrid_config.use_graph

        if use_vector:
            query_embedding = retriever.embedder.embed_query(query)
            vector_task = retriever.qdrant_store.hybrid_search_async(
                vector=query_embedding,
                query_text=query,
                limit=hybrid_config.qdrant_top_k,
                filters=hybrid_config.metadata_filter,
            )
        else:
            vector_task = None

        if use_graph:
            graph_task = retriever._graph_search_async(
                query,
                limit=hybrid_config.graph_limit,
                target_date=hybrid_config.target_date if hybrid_config.use_temporal else None,
                depth=hybrid_config.graph_depth,
                with_relations=hybrid_config.use_relationships,
            )
        else:
            graph_task = None

        active_tasks = [t for t in [vector_task, graph_task] if t is not None]
        results_list = await asyncio.gather(*active_tasks, return_exceptions=True)

        vector_hits = []
        graph_hits = []
        idx = 0
        if vector_task is not None:
            vector_hits = results_list[idx]
            if isinstance(vector_hits, Exception):
                print("Vector task error:")
                traceback.print_exception(type(vector_hits), vector_hits, vector_hits.__traceback__)
                vector_hits = []
            idx += 1
        if graph_task is not None:
            graph_hits = results_list[idx]
            if isinstance(graph_hits, Exception):
                print("Graph task error:")
                traceback.print_exception(type(graph_hits), graph_hits, graph_hits.__traceback__)
                graph_hits = []

        from src.graphrag.retriever import RetrievalResult
        vector_results = [
            RetrievalResult(
                id=h.id,
                content=h.payload.get("content", ""),
                metadata=h.payload,
                score=h.score,
                source="vector",
                vector_score=h.score,
            )
            for h in vector_hits
        ]

        print(f"Vector returned {len(vector_results)} results.")
        print(f"Graph returned {len(graph_hits)} results.")

        if vector_results and graph_hits:
            fused_results = retriever.fusion_engine.rrf_fusion(
                vector_results,
                graph_hits,
                limit=max(hybrid_config.qdrant_top_k, hybrid_config.graph_limit),
            )
        elif vector_results:
            fused_results = vector_results
        elif graph_hits:
            fused_results = list(graph_hits)
        else:
            fused_results = []

        print(f"After fusion: {len(fused_results)} results.")
        
        # Now let's try deduplication
        fused_results = retriever.fusion_engine.deduplicate_results(fused_results)
        print(f"After deduplication: {len(fused_results)} results.")

        # Try reranking
        if hybrid_config.use_rerank and retriever.reranker and fused_results:
            rerank_docs = [
                {"content": r.content, "metadata": r.metadata, "id": r.id}
                for r in fused_results
            ]
            print("Running rerank...")
            reranked = retriever.reranker.rerank(query, rerank_docs, top_n=len(fused_results))
            print(f"Reranker returned {len(reranked)} results.")
            rerank_map = {d["id"]: d.get("rerank_score", 0) for d in reranked}
            for r in fused_results:
                if r.id in rerank_map:
                    r.score = rerank_map[r.id]
            fused_results.sort(key=lambda x: x.score, reverse=True)
            print("Successfully sorted after reranking.")

        # Document-level diversity filtering
        final_results = []
        doc_counts = {}
        for r in fused_results:
            if len(final_results) >= hybrid_config.output_limit:
                break
            doc_identifier = r.metadata.get("doc_id") or r.metadata.get("title") or "unknown_doc"
            if doc_identifier != "unknown_doc":
                count = doc_counts.get(doc_identifier, 0)
                if count >= 3:
                    continue
                doc_counts[doc_identifier] = count + 1
            final_results.append({
                "id": r.id,
                "content": r.content,
                "metadata": r.metadata,
                "score": r.score,
                "source": r.source,
            })
        print(f"Final results: {len(final_results)}")

    except Exception as e:
        print("\n❌ CRASH DETECTED:")
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
