import json
import os
import sys
import time
from tqdm import tqdm
from typing import List

# Ensure project root is in path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.search.engine import LegalRetrievalEngine

class RetrievalBenchmarkRunner:
    def __init__(self, benchmark_path: str):
        self.benchmark_path = benchmark_path
        self.engine = LegalRetrievalEngine()

    def run_eval(self, k_values=[1, 5, 10], use_hyde=True, use_prf=True):
        with open(self.benchmark_path, "r", encoding="utf-8") as f:
            test_cases = json.load(f)

        results = []
        metrics = {f"recall@{k}": 0 for k in k_values}
        metrics["mrr"] = 0
        metrics["hard_neg_in_top5"] = 0
        total = len(test_cases)

        print(f"🚀 Running Evaluation on {total} cases...")
        
        failed_cases = []
        for idx, case in enumerate(tqdm(test_cases)):
            query = case["query"]
            gold_ids = [p["chunk_id"] for p in case["gold_passages"]]
            hard_neg_ids = case.get("hard_negatives", [])
            
            # Context-aware logic: check if benchmark specifies a context
            last_doc_id = case.get("metadata", {}).get("last_doc_id")
            expect_empty = case.get("evaluation", {}).get("expect_empty", False)
            
            # Perform search
            search_res = self.engine.retrieve(query, limit=max(k_values), use_hyde=use_hyde, use_prf=use_prf, last_doc_id=last_doc_id)
            candidates = search_res.get("candidates", [])
            retrieved_ids = [c.get("metadata", {}).get("id") for c in candidates]
            
            # Calculate metrics
            found_rank = None
            is_found_top10 = False
            
            # 1. Handle Negative Cases (Expected Empty)
            if expect_empty:
                if not retrieved_ids:
                    # Success: correctly returned empty for ambiguous/OOS query
                    for k in k_values: metrics[f"recall@{k}"] += 1
                    metrics["mrr"] += 1.0
                    continue
                else:
                    # Failure: guessed something when it should have been empty
                    failed_cases.append({
                        "id": case["id"],
                        "query": query,
                        "error_type": "false_positive_guessing",
                        "retrieved_top_1": retrieved_ids[0] if retrieved_ids else None
                    })
                    continue

            # 2. Handle Positive Cases
            for i, rid in enumerate(retrieved_ids):
                if rid in gold_ids:
                    if found_rank is None:
                        found_rank = i + 1
                    for k in k_values:
                        if i < k:
                            metrics[f"recall@{k}"] += 1
                    if i < 10:
                        is_found_top10 = True
            
            if not is_found_top10:
                failed_cases.append({
                    "id": case["id"],
                    "query": query,
                    "expected_gold_ids": gold_ids,
                    "retrieved_top_3": [
                        {"id": c.get("metadata", {}).get("id"), "content": c.get("content")[:200] + "..."} 
                        for c in candidates[:3]
                    ],
                    "metadata": case["metadata"]
                })

            # Calculate MRR and HardNeg leakage
            if found_rank:
                metrics["mrr"] += 1.0 / found_rank
            
            top_5_ids = retrieved_ids[:5]
            for hn_id in hard_neg_ids:
                if hn_id in top_5_ids:
                    metrics["hard_neg_in_top5"] += 1
                    break
            
            # Intermediate logging every 5 cases
            if (idx + 1) % 5 == 0:
                current_total = idx + 1
                temp_metrics = {k: (v / current_total) if "recall" in k or k in ["mrr", "hard_neg_in_top5"] else v 
                               for k, v in metrics.items()}
                print(f"\n[INTERMEDIATE RESULT - {current_total}/{total}]")
                print(f"Recall@1: {temp_metrics['recall@1']:.2%}, MRR: {temp_metrics['mrr']:.4f}, HardNegLeakage: {temp_metrics['hard_neg_in_top5']:.2%}")

        # Save failed cases (OUTSIDE LOOP)
        os.makedirs("eval_results", exist_ok=True)
        with open("eval_results/failed_cases.json", "w", encoding="utf-8") as f:
            json.dump(failed_cases, f, ensure_ascii=False, indent=2)
        print(f"\nSaved {len(failed_cases)} failed cases to eval_results/failed_cases.json")

        # Normalize metrics
        for k in k_values:
            metrics[f"recall@{k}"] /= total
        metrics["mrr"] /= total
        metrics["hard_neg_in_top5"] /= total

        self.print_results(metrics)
        return metrics

    def print_results(self, metrics):
        print("\n" + "="*50)
        print("📊 RETRIEVAL BENCHMARK RESULTS")
        print("="*50)
        print(f"Recall@1:  {metrics['recall@1']:.2%}")
        print(f"Recall@5:  {metrics['recall@5']:.2%}")
        print(f"Recall@10: {metrics['recall@10']:.2%}")
        print(f"MRR:       {metrics['mrr']:.4f}")
        print("-" * 50)
        print(f"Hard Negative Leakage (Top-5): {metrics['hard_neg_in_top5']:.2%}")
        print("="*50)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-hyde", action="store_true", help="Disable HyDE expansion")
    parser.add_argument("--no-prf", action="store_true", help="Disable PRF (Pseudo-Relevance Feedback)")
    parser.add_argument("--data", type=str, default="data/eval/retrieval_benchmark_small.json", help="Path to benchmark data")
    args = parser.parse_args()

    benchmark_file = args.data
    runner = RetrievalBenchmarkRunner(benchmark_file)
    runner.run_eval(use_hyde=not args.no_hyde, use_prf=not args.no_prf)
