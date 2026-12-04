import asyncio
import time
import json
import logging
from typing import Dict, Any, List
from datetime import datetime
from pathlib import Path

# Fix imports
import sys
project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from eval.metrics.calculators import calculate_latency_metrics
from src.search.engine import LegalRetrievalEngine
from src.graphrag.retriever import GraphRAGRetriever

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("system_comparison")

async def compare_engines(case_file: str, limit: int = 5):
    logger.info(f"🔍 Comparing Legacy vs GraphRAG using {case_file}")
    
    with open(case_file, 'r', encoding='utf-8') as f:
        cases = json.load(f)
    
    legacy_engine = LegalRetrievalEngine()
    graph_engine = GraphRAGRetriever()
    
    comparison_results = []
    
    # We'll test a subset if too many cases for quick comparison
    test_cases = cases[:20] if len(cases) > 20 else cases
    
    for i, case in enumerate(test_cases):
        query = case.get('query')
        if not query: continue
        
        logger.info(f"Processing [{i+1}/{len(test_cases)}]: {query[:40]}...")
        
        # 1. Test Legacy
        start_legacy = time.time()
        legacy_resp = await legacy_engine.retrieve_async(query, limit=limit)
        time_legacy = time.time() - start_legacy
        
        # 2. Test GraphRAG
        start_graph = time.time()
        graph_resp = await graph_engine.retrieve_hybrid(query, limit=limit)
        time_graph = time.time() - start_graph
        
        comparison_results.append({
            "query": query,
            "legacy": {
                "latency": time_legacy,
                "count": len(legacy_resp.get("candidates", [])),
                "top_score": legacy_resp.get("candidates", [{}])[0].get("score", 0) if legacy_resp.get("candidates") else 0
            },
            "graphrag": {
                "latency": time_graph,
                "count": len(graph_resp.results),
                "top_score": graph_resp.results[0].get("score", 0) if graph_resp.results else 0,
                "fallback": graph_resp.fallback_used
            }
        })

    # Summary
    legacy_times = [r["legacy"]["latency"] for r in comparison_results]
    graph_times = [r["graphrag"]["latency"] for r in comparison_results]
    
    legacy_perf = calculate_latency_metrics(legacy_times)
    graph_perf = calculate_latency_metrics(graph_times)
    
    report = {
        "timestamp": datetime.now().isoformat(),
        "total_compared": len(comparison_results),
        "legacy_metrics": legacy_perf,
        "graphrag_metrics": graph_perf,
        "details": comparison_results
    }
    
    output_path = Path(project_root) / "eval" / "results" / f"comparison_{int(time.time())}.json"
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        
    logger.info("✅ Comparison Complete.")
    logger.info(f"📊 Legacy Avg: {legacy_perf['mean']:.3f}s vs GraphRAG Avg: {graph_perf['mean']:.3f}s")
    return report

if __name__ == "__main__":
    benchmark_path = Path(project_root) / "eval" / "cases" / "retrieval_benchmark_small.json"
    if benchmark_path.exists():
        asyncio.run(compare_engines(str(benchmark_path)))
