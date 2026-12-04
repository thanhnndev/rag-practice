"""
Query all 50 test cases against Qdrant and update them with relative chunks.

Usage:
    uv run python scripts/update_relative_chunks.py
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TEST_CASES_PATH = Path(__file__).parent.parent / "eval" / "cases" / "education_graphrag_coverage_50.json"


async def main():
    """Query all test cases and update with relative chunks."""
    # Load test cases
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    logger.info(f"Loaded {len(test_cases)} test cases")

    # Initialize retriever
    from src.graphrag.retriever import GraphRAGRetriever
    retriever = GraphRAGRetriever()

    # Query each test case
    for i, tc in enumerate(test_cases):
        tc_id = tc.get("id", f"EDU-GR-{i+1:03d}")
        query = tc.get("query", "")

        logger.info(f"[{i+1}/{len(test_cases)}] Querying {tc_id}: {query[:60]}...")

        try:
            # Disable rerank to avoid 429 errors; use fused vector+graph scores instead
            from src.graphrag.config import GraphRAGConfig
            config = GraphRAGConfig(
                use_vector=True,
                use_graph=True,
                use_relationships=False,
                graph_depth=1,
                graph_limit=5,
                qdrant_top_k=10,
                output_limit=5,
                use_rerank=False,  # Skip reranker to avoid 429
                use_temporal=False,
                use_cache=False,
                vector_weight=retriever.vector_weight,
                graph_weight=retriever.graph_weight,
            )
            retrieval_result = await retriever.retrieve_with_config(query, config)
            results = retrieval_result.results if retrieval_result.results else []

            # Build relative_chunks array
            relative_chunks = []
            for r in results:
                # Use fused score (vector + graph combination)
                fused_score = r.get("score", 0)
                chunk = {
                    "id": r.get("id", ""),
                    "content": r.get("content", ""),
                    "score": round(fused_score, 4),
                    "source": r.get("source", ""),
                    "metadata": {
                        "title": r.get("metadata", {}).get("title", ""),
                        "doc_number": r.get("metadata", {}).get("doc_number", ""),
                        "link": r.get("metadata", {}).get("link", ""),
                    }
                }
                relative_chunks.append(chunk)

            # Update test case
            tc["relative_chunks"] = relative_chunks

            # Print verification info
            logger.info(f"  Found {len(relative_chunks)} chunks")
            for j, c in enumerate(relative_chunks):
                title = c["metadata"].get("title", "")
                score = c["score"]
                content_preview = c["content"][:120].replace("\n", " ")
                logger.info(f"    [{j+1}] score={score:.4f} | {title}")
                logger.info(f"        {content_preview}...")

        except Exception as e:
            logger.error(f"  Error querying {tc_id}: {e}")
            tc["relative_chunks"] = []

        # 7s delay between queries for better chunk retrieval and verification
        await asyncio.sleep(7)

    # Save updated test cases
    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(test_cases, f, ensure_ascii=False, indent=2)

    logger.info(f"\nUpdated all test cases with relative chunks")
    logger.info(f"Saved to: {TEST_CASES_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
