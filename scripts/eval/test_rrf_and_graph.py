import asyncio
from pathlib import Path
import sys
import logging

project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

# Set logging level to INFO to see our debug prints
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.config import GraphRAGConfig

async def main():
    retriever = GraphRAGRetriever()
    
    # Let's test a simple query that triggers Graph
    query = "Giáo viên mầm non hạng II cần có bao nhiêu năm công tác?"
    print(f"\n🔍 Testing query: '{query}'")
    
    # 1. Test Vector only
    print("\n--- VECTOR ONLY SEARCH ---")
    vec_config = GraphRAGConfig(
        use_vector=True,
        use_graph=False,
        qdrant_top_k=50,
        output_limit=15,
        use_rerank=True,
        use_cache=False,
    )
    vec_resp = await retriever.retrieve_with_config(query, vec_config)
    print(f"Vector returned {len(vec_resp.results)} results.")
    for idx, r in enumerate(vec_resp.results[:5]):
        print(f"[{idx+1}] ID={r['id']} | Score={r['score']:.4f} | Src={r['source']} | Content={r['content'][:150]}...")

    # 2. Test Graph only
    print("\n--- GRAPH ONLY SEARCH ---")
    graph_config = GraphRAGConfig(
        use_vector=False,
        use_graph=True,
        graph_limit=50,
        output_limit=15,
        use_rerank=True,
        use_cache=False,
    )
    graph_resp = await retriever.retrieve_with_config(query, graph_config)
    print(f"Graph returned {len(graph_resp.results)} results.")
    for idx, r in enumerate(graph_resp.results[:5]):
        print(f"[{idx+1}] ID={r['id']} | Score={r['score']:.4f} | Src={r['source']} | Content={r['content'][:150]}...")

    # 3. Test Hybrid
    print("\n--- HYBRID SEARCH (VECTOR + GRAPH) ---")
    hybrid_config = GraphRAGConfig(
        use_vector=True,
        use_graph=True,
        qdrant_top_k=50,
        graph_limit=50,
        output_limit=15,
        use_rerank=True,
        use_cache=False,
    )
    hybrid_resp = await retriever.retrieve_with_config(query, hybrid_config)
    print(f"Hybrid returned {len(hybrid_resp.results)} results.")
    for idx, r in enumerate(hybrid_resp.results[:5]):
        print(f"[{idx+1}] ID={r['id']} | Score={r['score']:.4f} | Src={r['source']} | Content={r['content'][:150]}...")

if __name__ == "__main__":
    asyncio.run(main())
