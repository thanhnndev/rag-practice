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

from src.eval.schemas import TestCase, EvalResult, BenchmarkSummary
from src.search.engine import LegalRetrievalEngine

class RetrievalRunner:
    def __init__(self, test_cases_path: str, results_dir: str = "eval_results"):
        self.test_cases_path = test_cases_path
        self.results_dir = results_dir
        self.engine = LegalRetrievalEngine()
        
        if not os.path.exists(results_dir):
            os.makedirs(results_dir)

    def load_test_cases(self) -> List[TestCase]:
        with open(self.test_cases_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return [TestCase(**item) for item in data]

    def calculate_metrics(self, case: TestCase, retrieved_results: List[dict]):
        """
        Calculate Hit Rate and MRR. 
        """
        expected_title = case.reference_doc.lower()
        expected_ids = [str(id) for id in (case.expected_doc_ids or [])]
        
        if expected_title in ["n/a (vague)", "out of scope"] and not expected_ids:
            return 0.0, 0.0, []

        hit = 0.0
        mrr = 0.0
        retrieved_ids = []

        for i, res in enumerate(retrieved_results):
            doc_id = str(res.get("metadata", {}).get("id", f"idx_{i}"))
            retrieved_ids.append(doc_id)

            is_match = False
            if expected_ids:
                if doc_id in expected_ids:
                    is_match = True
            else:
                title = res.get("metadata", {}).get("title", "").lower()
                content = res.get("content", "").lower()
                if expected_title in title or expected_title in content:
                    is_match = True

            if is_match:
                hit = 1.0
                mrr = 1.0 / (i + 1)
                break 
        
        return hit, mrr, retrieved_ids

    def run(self, limit=5):
        test_cases = self.load_test_cases()
        results = []
        
        print(f"🔍 Starting RETRIEVAL-ONLY Benchmark (Limit={limit}) on {len(test_cases)} cases...")
        start_time = time.time()

        for case in tqdm(test_cases):
            if case.reference_doc.lower() in ["n/a (vague)", "out of scope"]:
                continue

            try:
                hits = self.engine.retrieve(case.question, limit=limit)
                hit_rate, mrr, retrieved_ids = self.calculate_metrics(case, hits)
                
                results.append(EvalResult(
                    question=case.question,
                    expected_answer=case.expected_answer,
                    hit_rate=hit_rate,
                    mrr=mrr,
                    retrieved_ids=retrieved_ids,
                    judge_comment="Deterministic Retrieval Match"
                ))
                
            except Exception as e:
                print(f"Error processing '{case.question}': {e}")

        duration = time.time() - start_time
        summary = self._summarize(results, duration)
        self._save_results(summary, limit)
        return summary

    def _summarize(self, results: List[EvalResult], duration: float) -> BenchmarkSummary:
        total = len(results)
        avg_hit = sum(r.hit_rate for r in results) / total if total > 0 else 0
        avg_mrr = sum(r.mrr for r in results) / total if total > 0 else 0
        
        return BenchmarkSummary(
            total_cases=total,
            avg_hit_rate=round(avg_hit, 3),
            avg_mrr=round(avg_mrr, 3),
            results=results
        )

    def _save_results(self, summary: BenchmarkSummary, limit: int):
        filepath = os.path.join(self.results_dir, f"retrieval_results_top{limit}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(summary.model_dump(), f, ensure_ascii=False, indent=2)
        
        # Print Summary Table
        print("\n" + "="*40)
        print(f"📊 RETRIEVAL BENCHMARK SUMMARY (Top-{limit})")
        print("="*40)
        print(f"Total Cases: {summary.total_cases}")
        print(f"Average Hit Rate: {summary.avg_hit_rate:.2%}")
        print(f"Average MRR: {summary.avg_mrr:.3f}")
        print("="*40)

if __name__ == "__main__":
    runner = RetrievalRunner(test_cases_path="data/eval/synthetic_test_cases.json")
    runner.run(limit=10)
