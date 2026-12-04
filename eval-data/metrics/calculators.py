import statistics
import numpy as np
from typing import List, Dict, Any

def calculate_latency_metrics(latencies: List[float]) -> Dict[str, float]:
    """Calculate latency statistics (mean, median, p95, min, max)"""
    if not latencies:
        return {
            "mean": 0, "median": 0, "p95": 0, "min": 0, "max": 0
        }
    
    return {
        "mean": statistics.mean(latencies),
        "median": statistics.median(latencies),
        "p95": float(np.percentile(latencies, 95)),
        "min": min(latencies),
        "max": max(latencies),
        "total": sum(latencies)
    }

def calculate_retrieval_metrics(results: List[Dict[str, Any]], top_k_list: List[int] = [1, 5, 10]) -> Dict[str, float]:
    """
    Calculate retrieval metrics like Hit@K and MRR.
    Expected results format: List of { 'retrieved_ids': [...], 'relevant_ids': [...] }
    """
    metrics = {}
    total_queries = len(results)
    
    if total_queries == 0:
        return metrics

    for k in top_k_list:
        hits = 0
        for res in results:
            retrieved = res.get('retrieved_ids', [])[:k]
            relevant = set(res.get('relevant_ids', []))
            if any(rid in relevant for rid in retrieved):
                hits += 1
        metrics[f"hit_at_{k}"] = hits / total_queries

    # Calculate MRR
    rr_sum = 0
    for res in results:
        retrieved = res.get('retrieved_ids', [])
        relevant = set(res.get('relevant_ids', []))
        for i, rid in enumerate(retrieved):
            if rid in relevant:
                rr_sum += 1 / (i + 1)
                break
    metrics["mrr"] = rr_sum / total_queries
    
    return metrics
