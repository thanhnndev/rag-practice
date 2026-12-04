"""
Unified Pipeline Evaluation Script

Evaluates the unified GraphRAG pipeline against retrieval_benchmark_small.json (50 test cases).
Measures both quality (Hit@K, MRR, Recall) and performance (latency, pipeline behavior).

Usage:
    uv run python eval/scripts/evaluate_unified_pipeline.py

Output:
    eval/results/unified_pipeline_report_{timestamp}.json
    eval/results/unified_pipeline_summary_{timestamp}.md
"""

import asyncio
import os
import time
import json
import logging
import statistics
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field

import sys
project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
src_path = str(Path(project_root) / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.pipeline_builder import PipelineConfigBuilder
from src.services.semantic_router import SemanticRouter, Intent
from src.core.config import GRAPHRAG_VECTOR_WEIGHT, GRAPHRAG_GRAPH_WEIGHT

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("eval_unified_pipeline")


@dataclass
class QualityMetrics:
    """Quality metrics for a single query evaluation"""
    hit_at_1: bool = False
    hit_at_3: bool = False
    hit_at_5: bool = False
    hit_at_10: bool = False
    reciprocal_rank: float = 0.0
    precision_at_5: float = 0.0
    recall: float = 0.0
    gold_chunks_found: int = 0
    total_gold_chunks: int = 0
    hard_negatives_retrieved: int = 0


@dataclass
class PipelineBehavior:
    """Tracks pipeline decisions for a single query"""
    config_used_graph: bool = False
    config_used_rerank: bool = False
    config_qdrant_top_k: int = 20
    config_graph_limit: int = 20
    config_graph_depth: int = 1
    was_faq_shortcut: bool = False
    vector_results_count: int = 0
    graph_results_count: int = 0
    fused_results_count: int = 0
    intent: str = ""
    confidence: float = 0.0
    ambiguity: float = 0.0


@dataclass
class QueryEvalResult:
    """Complete evaluation result for a single query"""
    id: str
    query: str
    category: str
    difficulty: str
    latency: float = 0.0
    quality: QualityMetrics = field(default_factory=QualityMetrics)
    pipeline: PipelineBehavior = field(default_factory=PipelineBehavior)
    error: Optional[str] = None
    result_count: int = 0
    search_type: str = ""
    retrieved_chunk_ids: List[str] = field(default_factory=list)


class UnifiedPipelineEvaluator:
    def __init__(self):
        self.retriever = GraphRAGRetriever(
            vector_weight=GRAPHRAG_VECTOR_WEIGHT,
            graph_weight=GRAPHRAG_GRAPH_WEIGHT
        )
        self.config_builder = PipelineConfigBuilder()
        self.router = SemanticRouter()
        self.results_dir = Path(project_root) / "eval" / "results"
        self.results_dir.mkdir(exist_ok=True)

    def _evaluate_quality(self, retrieved_chunk_ids: List[str], gold_passages: List[Dict], hard_negatives: List[str]) -> QualityMetrics:
        """Calculate quality metrics based on gold passages and hard negatives"""
        metrics = QualityMetrics()
        
        gold_chunk_ids = [gp["chunk_id"] for gp in gold_passages if gp.get("chunk_id")]
        metrics.total_gold_chunks = len(gold_chunk_ids)
        
        if not gold_chunk_ids:
            # No gold passages (expect_empty or ambiguous queries)
            metrics.hit_at_1 = len(retrieved_chunk_ids) == 0
            metrics.hit_at_3 = len(retrieved_chunk_ids) == 0
            metrics.hit_at_5 = len(retrieved_chunk_ids) == 0
            metrics.hit_at_10 = len(retrieved_chunk_ids) == 0
            metrics.reciprocal_rank = 1.0 if len(retrieved_chunk_ids) == 0 else 0.0
            metrics.precision_at_5 = 1.0 if len(retrieved_chunk_ids) == 0 else 0.0
            metrics.recall = 1.0
            return metrics
        
        # Calculate Hit@K
        for k, attr in [(1, 'hit_at_1'), (3, 'hit_at_3'), (5, 'hit_at_5'), (10, 'hit_at_10')]:
            top_k = retrieved_chunk_ids[:k]
            metrics.__dict__[attr] = any(gid in top_k for gid in gold_chunk_ids)
        
        # Calculate MRR (Mean Reciprocal Rank)
        for i, chunk_id in enumerate(retrieved_chunk_ids):
            if chunk_id in gold_chunk_ids:
                metrics.reciprocal_rank = 1.0 / (i + 1)
                break
        
        # Calculate Precision@5
        top_5 = retrieved_chunk_ids[:5]
        if top_5:
            relevant_in_top_5 = sum(1 for cid in top_5 if cid in gold_chunk_ids)
            metrics.precision_at_5 = relevant_in_top_5 / len(top_5)
        
        # Calculate Recall
        if gold_chunk_ids:
            metrics.gold_chunks_found = sum(1 for gid in gold_chunk_ids if gid in retrieved_chunk_ids)
            metrics.recall = metrics.gold_chunks_found / len(gold_chunk_ids)
        
        # Count hard negatives retrieved
        metrics.hard_negatives_retrieved = sum(1 for cid in retrieved_chunk_ids if cid in hard_negatives)
        
        return metrics

    def _extract_chunk_ids(self, results: List[Dict]) -> List[str]:
        """Extract chunk IDs from retrieval results"""
        return [r.get("id", "") for r in results if r.get("id")]

    async def evaluate_query(self, case: Dict, limit: int = 10) -> QueryEvalResult:
        """Evaluate a single query through the unified pipeline"""
        query = case.get('query', '')
        case_id = case.get('id', 'unknown')
        gold_passages = case.get('gold_passages', [])
        hard_negatives = case.get('hard_negatives', [])
        metadata = case.get('metadata', {})
        eval_config = case.get('evaluation', {})
        expect_empty = eval_config.get('expect_empty', False)
        
        result = QueryEvalResult(
            id=case_id,
            query=query,
            category=metadata.get('category', 'unknown'),
            difficulty=metadata.get('difficulty', 'unknown')
        )
        
        start_time = time.time()
        
        try:
            # Build config using PipelineConfigBuilder
            config = self.config_builder.build_config(query, limit=limit)
            config.use_cache = False  # Disable caching during evaluation tasks to measure raw retrieval
            
            # Track pipeline behavior
            result.pipeline.config_used_graph = config.use_graph
            result.pipeline.config_used_rerank = config.use_rerank
            result.pipeline.config_qdrant_top_k = config.qdrant_top_k
            result.pipeline.config_graph_limit = config.graph_limit
            result.pipeline.config_graph_depth = config.graph_depth
            result.pipeline.was_faq_shortcut = getattr(config, 'is_faq_shortcut', False)
            
            # Get intent, confidence, ambiguity from router
            intent, confidence, ambiguity = self.router.route(query)
            result.pipeline.intent = intent.value
            result.pipeline.confidence = confidence
            result.pipeline.ambiguity = ambiguity
            
            # Handle FAQ shortcut
            if result.pipeline.was_faq_shortcut:
                result.latency = time.time() - start_time
                result.result_count = 0
                result.search_type = "faq_shortcut"
                result.retrieved_chunk_ids = []
                result.quality = self._evaluate_quality([], gold_passages, hard_negatives)
                return result
            
            # Run retrieval with config
            response = await self.retriever.retrieve_with_config(query, config)
            
            result.latency = time.time() - start_time
            result.result_count = len(response.results)
            result.search_type = response.search_type
            result.retrieved_chunk_ids = self._extract_chunk_ids(response.results)
            
            # Evaluate quality
            result.quality = self._evaluate_quality(result.retrieved_chunk_ids, gold_passages, hard_negatives)
            
            # Track pipeline behavior from response
            if hasattr(response, 'performance_metrics') and response.performance_metrics:
                result.pipeline.vector_results_count = response.performance_metrics.get('vector_count', 0)
                result.pipeline.graph_results_count = response.performance_metrics.get('graph_count', 0)
                result.pipeline.fused_results_count = response.performance_metrics.get('fused_count', 0)
            
        except Exception as e:
            result.error = str(e)
            result.latency = time.time() - start_time
            logger.error(f"Failed query {case_id}: {e}")
        
        return result

    async def run_evaluation(self, case_file: str, limit: int = 10) -> Dict[str, Any]:
        """Run full evaluation against a test case file"""
        logger.info(f"🚀 Starting unified pipeline evaluation on {case_file}...")
        
        with open(case_file, 'r', encoding='utf-8') as f:
            cases = json.load(f)
        
        logger.info(f"Loaded {len(cases)} test cases.")
        
        eval_results: List[QueryEvalResult] = []
        latencies = []
        
        for i, case in enumerate(cases):
            query = case.get('query')
            if not query:
                continue
            
            # Sleep between queries to respect API rate limits (e.g. Cohere free tier: 10 rq/min)
            if i > 0:
                reranker_type = os.getenv("RERANKER_TYPE", "LOCAL")
                embed_model_type = os.getenv("EMBEDDING_MODEL", "HF")
                if "COHERE" in (reranker_type, embed_model_type):
                    logger.info("Sleeping 6.5 seconds to respect Cohere 10 rq/min rate limit...")
                    await asyncio.sleep(6.5)
                else:
                    logger.info("Sleeping 0.5 seconds between queries...")
                    await asyncio.sleep(0.5)
                
            result = await self.evaluate_query(case, limit=limit)
            eval_results.append(result)
            
            if not result.error:
                latencies.append(result.latency)
            
            status = "✓" if not result.error else "✗"
            quality_str = f"H@1={result.quality.hit_at_1} H@5={result.quality.hit_at_5} MRR={result.quality.reciprocal_rank:.2f}"
            pipeline_str = f"graph={result.pipeline.config_used_graph} rerank={result.pipeline.config_used_rerank} top_k={result.pipeline.config_qdrant_top_k}"
            logger.info(f"[{i+1}/{len(cases)}] {status} '{query[:40]}...' | {result.latency:.3f}s | {quality_str} | {pipeline_str}")
        
        # Aggregate metrics
        report = self._build_report(eval_results, latencies, case_file)
        
        # Save report
        timestamp = int(time.time())
        report_path = self.results_dir / f"unified_pipeline_report_{timestamp}.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        # Generate summary markdown
        summary_path = self.results_dir / f"unified_pipeline_summary_{timestamp}.md"
        summary_md = self._generate_summary_md(report)
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(summary_md)
        
        logger.info(f"✅ Evaluation complete. Report saved to {report_path}")
        logger.info(f"📊 Summary saved to {summary_path}")
        logger.info(f"📊 Hit@5: {report['quality']['hit_at_5']:.2%} | MRR: {report['quality']['mrr']:.3f} | Avg Latency: {report['performance']['mean']:.3f}s")
        
        return report

    def _build_report(self, results: List[QueryEvalResult], latencies: List[float], case_file: str) -> Dict[str, Any]:
        """Build comprehensive evaluation report"""
        
        # Quality metrics aggregation
        successful = [r for r in results if not r.error]
        successful_retrieval = [r for r in successful if r.quality.total_gold_chunks > 0]
        
        hit_at_1 = sum(1 for r in successful if r.quality.hit_at_1) / len(successful) if successful else 0
        hit_at_3 = sum(1 for r in successful if r.quality.hit_at_3) / len(successful) if successful else 0
        hit_at_5 = sum(1 for r in successful if r.quality.hit_at_5) / len(successful) if successful else 0
        hit_at_10 = sum(1 for r in successful if r.quality.hit_at_10) / len(successful) if successful else 0
        mrr = statistics.mean([r.quality.reciprocal_rank for r in successful]) if successful else 0
        avg_precision_at_5 = statistics.mean([r.quality.precision_at_5 for r in successful]) if successful else 0
        avg_recall = statistics.mean([r.quality.recall for r in successful]) if successful else 0
        avg_hard_negatives = statistics.mean([r.quality.hard_negatives_retrieved for r in successful]) if successful else 0
        
        # Valid retrieval only metrics
        hit_at_1_valid = sum(1 for r in successful_retrieval if r.quality.hit_at_1) / len(successful_retrieval) if successful_retrieval else 0
        hit_at_3_valid = sum(1 for r in successful_retrieval if r.quality.hit_at_3) / len(successful_retrieval) if successful_retrieval else 0
        hit_at_5_valid = sum(1 for r in successful_retrieval if r.quality.hit_at_5) / len(successful_retrieval) if successful_retrieval else 0
        hit_at_10_valid = sum(1 for r in successful_retrieval if r.quality.hit_at_10) / len(successful_retrieval) if successful_retrieval else 0
        mrr_valid = statistics.mean([r.quality.reciprocal_rank for r in successful_retrieval]) if successful_retrieval else 0
        avg_recall_valid = statistics.mean([r.quality.recall for r in successful_retrieval]) if successful_retrieval else 0
        
        # Performance metrics
        perf_metrics = {
            "mean": statistics.mean(latencies) if latencies else 0,
            "median": statistics.median(latencies) if latencies else 0,
            "p95": sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0,
            "p99": sorted(latencies)[int(len(latencies) * 0.99)] if latencies else 0,
            "min": min(latencies) if latencies else 0,
            "max": max(latencies) if latencies else 0,
            "std_dev": statistics.stdev(latencies) if len(latencies) > 1 else 0
        }
        
        # Pipeline behavior analysis
        graph_usage = sum(1 for r in successful if r.pipeline.config_used_graph) / len(successful) if successful else 0
        rerank_usage = sum(1 for r in successful if r.pipeline.config_used_rerank) / len(successful) if successful else 0
        faq_shortcuts = sum(1 for r in successful if r.pipeline.was_faq_shortcut)
        avg_top_k = statistics.mean([r.pipeline.config_qdrant_top_k for r in successful]) if successful else 0
        avg_graph_limit = statistics.mean([r.pipeline.config_graph_limit for r in successful]) if successful else 0
        
        # Intent distribution
        intent_counts = {}
        for r in successful:
            intent = r.pipeline.intent
            intent_counts[intent] = intent_counts.get(intent, 0) + 1
        
        # Category breakdown
        category_metrics = {}
        for r in successful:
            cat = r.category
            if cat not in category_metrics:
                category_metrics[cat] = {"count": 0, "hit_at_5": 0, "mrr": 0, "latency": []}
            category_metrics[cat]["count"] += 1
            if r.quality.hit_at_5:
                category_metrics[cat]["hit_at_5"] += 1
            category_metrics[cat]["mrr"] += r.quality.reciprocal_rank
            category_metrics[cat]["latency"].append(r.latency)
        
        for cat in category_metrics:
            cat_data = category_metrics[cat]
            cat_data["hit_at_5"] = cat_data["hit_at_5"] / cat_data["count"]
            cat_data["mrr"] = cat_data["mrr"] / cat_data["count"]
            cat_data["avg_latency"] = statistics.mean(cat_data["latency"])
            del cat_data["latency"]
        
        # Difficulty breakdown
        difficulty_metrics = {}
        for r in successful:
            diff = r.difficulty
            if diff not in difficulty_metrics:
                difficulty_metrics[diff] = {"count": 0, "hit_at_5": 0, "mrr": 0}
            difficulty_metrics[diff]["count"] += 1
            if r.quality.hit_at_5:
                difficulty_metrics[diff]["hit_at_5"] += 1
            difficulty_metrics[diff]["mrr"] += r.quality.reciprocal_rank
        
        for diff in difficulty_metrics:
            diff_data = difficulty_metrics[diff]
            diff_data["hit_at_5"] = diff_data["hit_at_5"] / diff_data["count"]
            diff_data["mrr"] = diff_data["mrr"] / diff_data["count"]
        
        # Build final report
        report = {
            "timestamp": datetime.now().isoformat(),
            "case_file": str(case_file),
            "total_cases": len(results),
            "successful": len(successful),
            "failed": len(results) - len(successful),
            "quality": {
                "hit_at_1": hit_at_1,
                "hit_at_3": hit_at_3,
                "hit_at_5": hit_at_5,
                "hit_at_10": hit_at_10,
                "mrr": mrr,
                "precision_at_5": avg_precision_at_5,
                "recall": avg_recall,
                "avg_hard_negatives_retrieved": avg_hard_negatives,
                "hit_at_1_valid": hit_at_1_valid,
                "hit_at_3_valid": hit_at_3_valid,
                "hit_at_5_valid": hit_at_5_valid,
                "hit_at_10_valid": hit_at_10_valid,
                "mrr_valid": mrr_valid,
                "recall_valid": avg_recall_valid
            },
            "performance": perf_metrics,
            "pipeline_behavior": {
                "graph_usage_rate": graph_usage,
                "rerank_usage_rate": rerank_usage,
                "faq_shortcuts": faq_shortcuts,
                "avg_qdrant_top_k": avg_top_k,
                "avg_graph_limit": avg_graph_limit
            },
            "intent_distribution": intent_counts,
            "category_breakdown": category_metrics,
            "difficulty_breakdown": difficulty_metrics,
            "results": [
                {
                    "id": r.id,
                    "query": r.query,
                    "category": r.category,
                    "difficulty": r.difficulty,
                    "latency": r.latency,
                    "hit_at_1": r.quality.hit_at_1,
                    "hit_at_5": r.quality.hit_at_5,
                    "mrr": r.quality.reciprocal_rank,
                    "recall": r.quality.recall,
                    "result_count": r.result_count,
                    "search_type": r.search_type,
                    "intent": r.pipeline.intent,
                    "confidence": r.pipeline.confidence,
                    "ambiguity": r.pipeline.ambiguity,
                    "used_graph": r.pipeline.config_used_graph,
                    "used_rerank": r.pipeline.config_used_rerank,
                    "error": r.error
                }
                for r in results
            ]
        }
        
        return report

    def _generate_summary_md(self, report: Dict[str, Any]) -> str:
        """Generate human-readable markdown summary"""
        q = report["quality"]
        p = report["performance"]
        pb = report["pipeline_behavior"]
        
        md = f"""# Unified Pipeline Evaluation Summary

**Date**: {report["timestamp"]}
**Test Cases**: {report["total_cases"]} ({report["successful"]} successful, {report["failed"]} failed)
**Case File**: {report["case_file"]}

## Quality Metrics

| Metric | All Cases | Valid Retrieval Cases Only |
|--------|:-----------:|:--------------------------:|
| **Hit@1** | {q["hit_at_1"]:.2%} | **{q.get("hit_at_1_valid", 0.0):.2%}** |
| **Hit@3** | {q["hit_at_3"]:.2%} | **{q.get("hit_at_3_valid", 0.0):.2%}** |
| **Hit@5** | {q["hit_at_5"]:.2%} | **{q.get("hit_at_5_valid", 0.0):.2%}** |
| **Hit@10** | {q["hit_at_10"]:.2%} | **{q.get("hit_at_10_valid", 0.0):.2%}** |
| **MRR** | {q["mrr"]:.3f} | **{q.get("mrr_valid", 0.0):.3f}** |
| **Precision@5** | {q["precision_at_5"]:.3f} | *N/A* |
| **Recall** | {q["recall"]:.2%} | **{q.get("recall_valid", 0.0):.2%}** |
| **Avg Hard Negatives** | {q["avg_hard_negatives_retrieved"]:.2f} | *N/A* |

## Performance Metrics

| Metric | Value |
|--------|-------|
| Mean Latency | {p["mean"]:.3f}s |
| Median Latency | {p["median"]:.3f}s |
| P95 Latency | {p["p95"]:.3f}s |
| P99 Latency | {p["p99"]:.3f}s |
| Min Latency | {p["min"]:.3f}s |
| Max Latency | {p["max"]:.3f}s |

## Pipeline Behavior

| Metric | Value |
|--------|-------|
| Graph Usage Rate | {pb["graph_usage_rate"]:.2%} |
| Rerank Usage Rate | {pb["rerank_usage_rate"]:.2%} |
| FAQ Shortcuts | {pb["faq_shortcuts"]} |
| Avg Qdrant top_k | {pb["avg_qdrant_top_k"]:.1f} |
| Avg Graph Limit | {pb["avg_graph_limit"]:.1f} |

## Intent Distribution

| Intent | Count |
|--------|-------|
"""
        for intent, count in report["intent_distribution"].items():
            md += f"| {intent} | {count} |\n"
        
        md += """
## Category Breakdown

| Category | Count | Hit@5 | MRR | Avg Latency |
|----------|-------|-------|-----|-------------|
"""
        for cat, metrics in report["category_breakdown"].items():
            md += f"| {cat} | {metrics['count']} | {metrics['hit_at_5']:.2%} | {metrics['mrr']:.3f} | {metrics['avg_latency']:.3f}s |\n"
        
        md += """
## Difficulty Breakdown

| Difficulty | Count | Hit@5 | MRR |
|------------|-------|-------|-----|
"""
        for diff, metrics in report["difficulty_breakdown"].items():
            md += f"| {diff} | {metrics['count']} | {metrics['hit_at_5']:.2%} | {metrics['mrr']:.3f} |\n"
        
        md += """
## Per-Query Results

| ID | Query | Hit@5 | MRR | Latency | Intent | Graph | Rerank |
|----|-------|-------|-----|---------|--------|-------|--------|
"""
        for r in report["results"]:
            query_short = r["query"][:50] + "..." if len(r["query"]) > 50 else r["query"]
            error_mark = " ⚠️" if r.get("error") else ""
            md += f"| {r['id']} | {query_short} | {'✓' if r['hit_at_5'] else '✗'} | {r['mrr']:.2f} | {r['latency']:.3f}s | {r['intent']} | {'✓' if r['used_graph'] else '✗'} | {'✓' if r['used_rerank'] else '✗'}{error_mark} |\n"
        
        return md


if __name__ == "__main__":
    import sys
    evaluator = UnifiedPipelineEvaluator()
    
    if len(sys.argv) > 1:
        benchmark_path = Path(sys.argv[1])
    else:
        benchmark_path = Path(project_root) / "eval" / "cases" / "retrieval_benchmark_small.json"
    
    if benchmark_path.exists():
        asyncio.run(evaluator.run_evaluation(str(benchmark_path)))
    else:
        logger.error(f"Benchmark file not found at {benchmark_path}")
