import json
import time
import os
import logging
from datetime import datetime
from tqdm import tqdm
from typing import Any, List
from src.eval.schemas import TestCase, EvalResult, BenchmarkSummary
from src.eval.judge import AIJudge
from src.agent.agent import create_agent, run_agent_loop

logger = logging.getLogger(__name__)

class BenchmarkRunner:
    def __init__(self, test_cases_path: str, results_dir: str = "eval_results"):
        self.test_cases_path = test_cases_path
        self.results_dir = results_dir
        self.agent_client = create_agent()
        self.judge = AIJudge()
        
        if not os.path.exists(results_dir):
            os.makedirs(results_dir)

    def load_test_cases(self) -> List[TestCase]:
        with open(self.test_cases_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return [TestCase(**item) for item in data]

    @staticmethod
    def _case_metadata(case: TestCase) -> dict[str, Any]:
        return {
            "reference_doc": case.reference_doc,
            "expected_doc_ids": case.expected_doc_ids or [],
            "supporting_excerpt": case.supporting_excerpt,
            "chunk_breadcrumb": case.chunk_breadcrumb,
            "chunk_hash": case.chunk_hash,
        }

    def run(self):
        test_cases = self.load_test_cases()
        results = []
        
        print(f"🚀 Starting Benchmark on {len(test_cases)} cases...")
        
        for case in tqdm(test_cases):
            try:
                # 1. Get Agent response using run_agent_loop
                actual_response = run_agent_loop(self.agent_client, case.question)
                
                # 2. Add delay to avoid Rate Limit
                time.sleep(1.5)
                
                # 3. Judge the response
                eval_res = self.judge.evaluate(case, actual_response)
                eval_res.metadata = {
                    **(eval_res.metadata or {}),
                    **self._case_metadata(case),
                    "response_length": len(actual_response or ""),
                }
                results.append(eval_res)
                
            except Exception as e:
                logger.error(f"Failed to process case '{case.question}': {e}")

        # 4. Summarize and Save
        summary = self._summarize(results)
        self._save_results(summary)
        self._generate_report(summary)
        
        print(f"✅ Benchmark Complete. Results saved to {self.results_dir}")
        return summary

    def _summarize(self, results: List[EvalResult]) -> BenchmarkSummary:
        if not results:
            return BenchmarkSummary(total_cases=0, avg_faithfulness=0, avg_relevance=0, avg_citation=0, results=[])
            
        total = len(results)
        avg_f = sum(r.faithfulness for r in results) / total
        avg_r = sum(r.relevance for r in results) / total
        avg_c = sum(r.citation for r in results) / total
        
        return BenchmarkSummary(
            total_cases=total,
            avg_faithfulness=round(avg_f, 2),
            avg_relevance=round(avg_r, 2),
            avg_citation=round(avg_c, 2),
            results=results
        )

    def _save_results(self, summary: BenchmarkSummary):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(self.results_dir, f"results_{timestamp}.json")
        # Also save as latest for easy access
        latest_path = os.path.join(self.results_dir, "latest_results.json")
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(summary.model_dump(), f, ensure_ascii=False, indent=2)
        with open(latest_path, "w", encoding="utf-8") as f:
            json.dump(summary.model_dump(), f, ensure_ascii=False, indent=2)

    def _generate_report(self, summary: BenchmarkSummary):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        report = f"""# BENCHMARK REPORT - {timestamp}

## 📊 Overall Performance
- **Total Test Cases**: {summary.total_cases}
- **Average Faithfulness**: {summary.avg_faithfulness}/10
- **Average Relevance**: {summary.avg_relevance}/10
- **Average Citation Accuracy**: {summary.avg_citation}/10

---

## 📝 Detailed Results

| Case # | Question | Faithfulness | Relevance | Citation | Breadcrumb | Comment |
|--------|----------|--------------|-----------|----------|------------|---------|
"""
        for i, r in enumerate(summary.results):
            breadcrumb = (r.metadata or {}).get("chunk_breadcrumb", "") or ""
            safe_comment = str(r.judge_comment).replace("|", "\\|").replace("\n", " ")
            safe_breadcrumb = str(breadcrumb).replace("|", "\\|").replace("\n", " ")
            report += (
                f"| {i+1} | {r.question[:50]}... | {r.faithfulness} | {r.relevance} | {r.citation} | "
                f"{safe_breadcrumb[:28]} | {safe_comment} |\n"
            )

        report_path = os.path.join(self.results_dir, "BENCHMARK_REPORT.md")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)
