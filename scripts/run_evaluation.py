#!/usr/bin/env python3
"""Run a LangSmith evaluation experiment against the live RAG pipeline.

Uses the dataset created by ``scripts/create_eval_dataset.py`` and the
evaluator functions from ``src.eval.evaluators`` to run an evaluation
experiment and print a human-readable summary.

Usage:
    python scripts/run_evaluation.py

Exits 0 on success. Exits 0 with a message if LANGSMITH_API_KEY is not set.
Exits 1 if the langsmith package is not installed.
"""

import os
import sys

DATASET_NAME = "luat-giao-duc-qa-v1"


def main() -> int:
    # ------------------------------------------------------------------
    # 1. Graceful degradation — missing API key
    # ------------------------------------------------------------------
    api_key = os.getenv("LANGSMITH_API_KEY", "")
    if not api_key:
        print(
            "LANGSMITH_API_KEY is not set. Skipping evaluation experiment.\n"
            "Set the environment variable and re-run to evaluate."
        )
        return 0

    # ------------------------------------------------------------------
    # 2. Import langsmith.evaluation — handle missing package
    # ------------------------------------------------------------------
    try:
        from langsmith.evaluation import evaluate
    except ImportError:
        print(
            "Error: langsmith.evaluation module is not available.\n"
            "Install with: pip install langsmith>=0.1.0"
        )
        return 1

    # ------------------------------------------------------------------
    # 3. Build target_fn wrapping agent.run()
    # ------------------------------------------------------------------
    def target_fn(inputs: dict) -> dict:
        """Call the LegalAgent with a question and return the response."""
        from src.agent.agent import LegalAgent

        agent = LegalAgent()
        question = inputs["question"]
        response = agent.run(question)
        return {"response": response}

    # ------------------------------------------------------------------
    # 4. Import evaluator functions
    # ------------------------------------------------------------------
    from src.eval.evaluators import (
        answer_completeness,
        answer_relevance,
        legal_citation_present,
    )

    # ------------------------------------------------------------------
    # 5. Run evaluation experiment
    # ------------------------------------------------------------------
    print(f"Starting evaluation on dataset '{DATASET_NAME}'...")
    print(f"Using evaluators: answer_relevance, legal_citation_present, answer_completeness")
    print()

    results = evaluate(
        target_fn,
        data=DATASET_NAME,
        evaluators=[answer_relevance, legal_citation_present, answer_completeness],
        num_repetitions=1,
        experiment_prefix="legal-qa-eval",
        max_concurrency=0,  # sequential to avoid API rate limits
    )

    # ------------------------------------------------------------------
    # 6. Print summary
    # ------------------------------------------------------------------
    scores_by_key: dict[str, list[float]] = {}
    total_examples = 0

    for result in results:
        total_examples += 1
        for feedback in result["evaluation_results"]["results"]:
            key = feedback.get("key", "unknown")
            score = feedback.get("score", 0.0)
            if isinstance(score, bool):
                score = 1.0 if score else 0.0
            scores_by_key.setdefault(key, []).append(float(score))

    print("=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"Total examples evaluated: {total_examples}")
    print()

    for metric_key in sorted(scores_by_key):
        scores = scores_by_key[metric_key]
        avg = sum(scores) / len(scores) if scores else 0.0
        min_s = min(scores) if scores else 0.0
        max_s = max(scores) if scores else 0.0
        print(f"  {metric_key:30s}  avg={avg:.4f}  min={min_s:.4f}  max={max_s:.4f}  n={len(scores)}")

    print()
    print("Evaluation complete. View results in the LangSmith dashboard.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
