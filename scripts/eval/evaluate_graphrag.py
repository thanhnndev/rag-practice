import asyncio
import time
import json
import logging
import statistics
from typing import Dict, Any, List
from datetime import datetime
from pathlib import Path

# Fix imports for running as a script within the project
import sys
project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from eval.metrics.calculators import calculate_latency_metrics
from src.graphrag.retriever import GraphRAGRetriever
from src.core.config import GRAPHRAG_VECTOR_WEIGHT, GRAPHRAG_GRAPH_WEIGHT

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("eval_graphrag")

class GraphRAGEvaluator:
    def __init__(self):
        self.retriever = GraphRAGRetriever(
            vector_weight=GRAPHRAG_VECTOR_WEIGHT,
            graph_weight=GRAPHRAG_GRAPH_WEIGHT
        )
        self.results_dir = Path(project_root) / "eval" / "results"
        self.results_dir.mkdir(exist_ok=True)

    async def run_benchmark(self, case_file: str, limit: int = 5):
        logger.info(f"🚀 Starting evaluation on {case_file}...")
        
        with open(case_file, 'r', encoding='utf-8') as f:
            cases = json.load(f)
        
        logger.info(f"Loaded {len(cases)} test cases.")
        
        eval_results = []
        latencies = []
        
        for i, case in enumerate(cases):
            query = case.get('query')
            if not query: continue
            
            start_time = time.time()
            try:
                # Use the production GraphRAGRetriever
                response = await self.retriever.retrieve_hybrid(query, limit=limit)
                duration = time.time() - start_time
                
                latencies.append(duration)
                eval_results.append({
                    "id": case.get('id', i),
                    "query": query,
                    "latency": duration,
                    "result_count": len(response.results),
                    "source_types": [r.get('source') for r in response.results],
                    "search_type": response.search_type,
                    "fallback_used": response.fallback_used
                })
                
                logger.info(f"[{i+1}/{len(cases)}] Query: '{query[:30]}...' | Time: {duration:.3f}s | Results: {len(response.results)}")
            except Exception as e:
                logger.error(f"Failed query {i+1}: {e}")
                eval_results.append({
                    "id": case.get('id', i),
                    "query": query,
                    "error": str(e)
                })

        # Summary
        perf_metrics = calculate_latency_metrics(latencies)
        report = {
            "timestamp": datetime.now().isoformat(),
            "case_file": str(case_file),
            "total_cases": len(cases),
            "successful": len(latencies),
            "performance": perf_metrics,
            "results": eval_results
        }
        
        report_path = self.results_dir / f"report_graphrag_{int(time.time())}.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            
        logger.info(f"✅ Evaluation complete. Report saved to {report_path}")
        logger.info(f"📊 Avg Latency: {perf_metrics['mean']:.3f}s | P95: {perf_metrics['p95']:.3f}s")
        
        return report

if __name__ == "__main__":
    evaluator = GraphRAGEvaluator()
    benchmark_path = Path(project_root) / "eval" / "cases" / "retrieval_benchmark_small.json"
    if benchmark_path.exists():
        asyncio.run(evaluator.run_benchmark(str(benchmark_path)))
    else:
        logger.error(f"Benchmark file not found at {benchmark_path}")
