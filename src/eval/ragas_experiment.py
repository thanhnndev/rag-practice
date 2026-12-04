"""
RAGAS Experiment Runner — End-to-end RAGAS evaluation with Langfuse integration.

Uses RAGAS v0.4.x best practices:
- Custom Vietnamese legal prompts for faithfulness (NLIStatementPrompt with domain examples)
- ragas.evaluate() with all metrics in a SINGLE batch call (not 5 separate calls per item)
- Scores stored in Langfuse with per-item evaluators

Metrics:
  - faithfulness: Is the answer factually consistent with retrieved contexts?
  - answer_relevancy: Does the answer address the question?
  - context_precision: Are the retrieved contexts relevant to the question?
  - context_recall: How much of the reference answer is covered by contexts?
  - citation: Does the response cite Vietnamese legal sources correctly? (custom)

Usage:
    from src.eval.ragas_experiment import run_ragas_experiment

    result = run_ragas_experiment(
        dataset_name="legal-qa-ragas",
        experiment_name="ragas-eval-v1",
        num_cases=20,
        model="gpt-4o-mini",
    )
"""

import json
import logging
import math
import os
import time
from pathlib import Path
from typing import Any, Optional

from src.core.config import LANGFUSE_ENABLED, LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, OPENAI_API_KEY

logger = logging.getLogger(__name__)

TEST_CASES_DIR = Path(__file__).parent.parent.parent / "data" / "eval"
TEST_CASES_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_test_cases(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize different testcase schemas into the format this runner expects."""
    normalized: list[dict[str, Any]] = []

    for tc in raw or []:
        if isinstance(tc, dict) and "query" in tc and "retrieval_targets" in tc:
            rt = tc.get("retrieval_targets") or {}
            must_include = rt.get("answer_must_include") or []
            evidence = rt.get("evidence_requirements") or []
            expected_answer = rt.get("expected_answer", "")

            if not expected_answer:
                parts: list[str] = []
                if isinstance(must_include, list) and must_include:
                    parts.append("Nội dung cần có: " + "; ".join(str(x) for x in must_include))
                if isinstance(evidence, list) and evidence:
                    parts.append("Căn cứ: " + "; ".join(str(x) for x in evidence))
                expected_answer = ". ".join(parts).strip()

            # Extract expected chunk IDs for citation accuracy
            expected_chunk_ids = tc.get("expected_citations", [])
            expected_chunk_titles = tc.get("expected_chunk_titles", [])

            normalized.append(
                {
                    "id": tc.get("id", ""),
                    "category": "coverage",
                    "question": str(tc.get("query", "")),
                    "expected_answer": expected_answer,
                    "reference_doc": "",
                    "supporting_excerpt": "",
                    "chunk_breadcrumb": "",
                    "coverage": tc.get("coverage", []),
                    "difficulty": tc.get("difficulty", ""),
                    "intent_type": tc.get("intent_type", ""),
                    "expected_chunk_ids": expected_chunk_ids,
                    "expected_chunk_titles": expected_chunk_titles,
                }
            )
            continue

        if isinstance(tc, dict) and "question" in tc:
            normalized.append(tc)

    return normalized


def _get_langfuse_client():
    """Create and return a Langfuse client."""
    if not LANGFUSE_ENABLED:
        raise RuntimeError("Langfuse not configured")
    try:
        from langfuse import Langfuse
    except ImportError:
        raise RuntimeError("langfuse SDK not installed")
    return Langfuse(
        public_key=LANGFUSE_PUBLIC_KEY,
        secret_key=LANGFUSE_SECRET_KEY,
        host=LANGFUSE_HOST,
    )


def generate_test_cases(
    num_cases: int = 20,
    output_path: Optional[str] = None,
) -> list[dict]:
    """Generate synthetic test cases using the existing generator."""
    from src.eval.generate_test_cases import SyntheticTestCaseGenerator

    if output_path is None:
        output_path = str(TEST_CASES_DIR / "synthetic_test_cases.json")

    generator = SyntheticTestCaseGenerator()
    chunks = generator.get_random_chunks(limit=max(num_cases, 50))
    test_cases = []

    logger.info(f"Generating {num_cases} synthetic test cases from {len(chunks)} chunks")
    for chunk in chunks:
        case = generator.generate_case(chunk)
        if case:
            test_cases.append(case)
        if len(test_cases) >= num_cases:
            break

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(test_cases, f, ensure_ascii=False, indent=2)

    logger.info(f"Generated {len(test_cases)} test cases → {output_path}")
    return test_cases


def _run_rag_pipeline(question: str) -> dict[str, Any]:
    """Run the full RAG pipeline for a single question."""
    import nest_asyncio
    nest_asyncio.apply()

    from src.agent.agent import create_agent, run_agent_loop
    from src.graphrag.retriever import GraphRAGRetriever
    import asyncio

    retriever = GraphRAGRetriever()
    loop = asyncio.new_event_loop()
    try:
        retrieval_result = loop.run_until_complete(retriever.retrieve_hybrid(question, limit=5))
        contexts = [r["content"] for r in retrieval_result.results] if retrieval_result.results else []
        titles = [r["metadata"].get("title", "") for r in retrieval_result.results]
        # Keep full chunk objects for citation accuracy evaluation
        retrieved_chunks = retrieval_result.results if retrieval_result.results else []
    finally:
        loop.close()

    if not contexts:
        contexts = ["Không tìm thấy tài liệu pháp lý liên quan."]
        titles = []
        retrieved_chunks = []

    start = time.monotonic()
    agent = create_agent()
    answer = run_agent_loop(agent, question)
    latency_ms = int((time.monotonic() - start) * 1000)

    return {
        "answer": answer,
        "contexts": contexts[:5],
        "titles": titles[:5],
        "retrieved_chunks": retrieved_chunks[:5],
        "latency_ms": latency_ms,
    }


def _ragas_evaluate_batch(
    samples: list[dict[str, Any]],
    model: str = "gpt-4o-mini",
) -> list[dict[str, float]]:
    """Run single-prompt LLM judge on ALL samples.

    Uses ONE LLM call per sample (vs ~15 calls with separate RAGAS metrics).
    Evaluates all 5 metrics: faithfulness, answer_relevancy, context_precision,
    context_recall, citation.

    Speed: ~3s per sample with gpt-4o-mini
    Cost: ~$0.0001 per sample
    """
    from src.eval.single_prompt_judge import evaluate_sample_sync

    scores_list = []
    for i, sample in enumerate(samples):
        scores = evaluate_sample_sync(
            question=sample["question"],
            contexts=sample["contexts"],
            answer=sample["answer"],
            reference=sample.get("reference", ""),
            model=model,
        )
        scores_list.append(scores)

    return scores_list


def run_ragas_experiment(
    dataset_name: str = "legal-qa-ragas",
    experiment_name: str = "ragas-eval",
    num_cases: int = 20,
    model: str = "gpt-4o-mini",
    max_concurrency: int = 3,
    test_cases_path: Optional[str] = None,
) -> dict[str, Any]:
    """Run a full RAGAS evaluation experiment with Langfuse v4 SDK.

    Phase 1: Run RAG pipeline for all items (concurrent)
    Phase 2: Run RAGAS evaluation on ALL samples in a SINGLE batch call
    Phase 3: Log scores to Langfuse
    """
    import nest_asyncio
    nest_asyncio.apply()

    if not LANGFUSE_ENABLED:
        raise RuntimeError("Langfuse not configured. Set LANGFUSE_* env vars.")

    client = _get_langfuse_client()

    # Step 1: Load or create dataset
    existing_dataset = None
    try:
        existing_dataset = client.get_dataset(dataset_name)
    except Exception:
        pass

    if existing_dataset and existing_dataset.items:
        logger.info(f"Using existing Langfuse dataset: {dataset_name} ({len(existing_dataset.items)} items)")
        test_cases = []
        for item in existing_dataset.items:
            tc = {
                "question": item.input.get("question", item.input.get("query", "")),
                "expected_answer": item.expected_output.get("expected_answer", ""),
                "reference_doc": item.expected_output.get("reference_doc", ""),
                "supporting_excerpt": item.expected_output.get("supporting_excerpt", ""),
            }
            test_cases.append(tc)
    else:
        if test_cases_path is None:
            test_cases_path = str(TEST_CASES_DIR / "synthetic_test_cases.json")

        if not os.path.exists(test_cases_path):
            logger.info(f"Test cases not found at {test_cases_path}, generating...")
            generate_test_cases(num_cases=num_cases, output_path=test_cases_path)

        with open(test_cases_path, "r", encoding="utf-8") as f:
            test_cases = json.load(f)

        if not test_cases:
            raise ValueError(f"No test cases found in {test_cases_path}")

        logger.info(f"Creating Langfuse dataset: {dataset_name}")
        client.create_dataset(name=dataset_name, description=f"RAGAS evaluation dataset — {len(test_cases)} cases")

        for tc in test_cases:
            client.create_dataset_item(
                dataset_name=dataset_name,
                input={"question": tc.get("question", "")},
                expected_output={
                    "expected_answer": tc.get("expected_answer", ""),
                    "reference_doc": tc.get("reference_doc", ""),
                    "supporting_excerpt": tc.get("supporting_excerpt", ""),
                },
                metadata={
                    "category": tc.get("category", "legal"),
                    "chunk_breadcrumb": tc.get("chunk_breadcrumb", ""),
                },
            )

        logger.info(f"Dataset {dataset_name} created with {len(test_cases)} items")

    # Step 2: Run RAG pipeline + single-prompt judge via Langfuse run_experiment
    logger.info(f"Running evaluation for {len(test_cases)} items via Langfuse run_experiment...")
    eval_start = time.monotonic()

    try:
        from langfuse import Langfuse, Evaluation
        lf_client = Langfuse(
            public_key=LANGFUSE_PUBLIC_KEY,
            secret_key=LANGFUSE_SECRET_KEY,
            host=LANGFUSE_HOST,
        )

        lf_dataset = lf_client.get_dataset(dataset_name)

        def task_fn(*, item, **kwargs):
            """Run RAG pipeline + single-prompt judge for one dataset item."""
            question = item.input.get("question", "")
            reference = item.expected_output.get("expected_answer", "")
            expected_chunk_ids = item.metadata.get("expected_chunk_ids", []) if item.metadata else []

            # Run RAG pipeline
            pipeline_result = _run_rag_pipeline(question)
            answer = pipeline_result["answer"]
            contexts = pipeline_result["contexts"]
            retrieved_chunks = pipeline_result.get("retrieved_chunks", [])

            # Run single-prompt judge with chunk citation accuracy
            from src.eval.single_prompt_judge import evaluate_sample_sync
            scores = evaluate_sample_sync(
                question=question,
                contexts=contexts,
                answer=answer,
                reference=reference,
                model=model,
                retrieved_chunks=retrieved_chunks,
                expected_chunk_ids=expected_chunk_ids,
            )

            return {
                "answer": answer,
                "scores": scores,
                "latency_ms": pipeline_result["latency_ms"],
            }

        def faithfulness_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="faithfulness", value=scores.get("faithfulness", 0.0), data_type="NUMERIC")

        def answer_relevancy_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="answer_relevancy", value=scores.get("answer_relevancy", 0.0), data_type="NUMERIC")

        def context_precision_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="context_precision", value=scores.get("context_precision", 0.0), data_type="NUMERIC")

        def context_recall_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="context_recall", value=scores.get("context_recall", 0.0), data_type="NUMERIC")

        def citation_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="citation", value=scores.get("citation", 0.0), data_type="NUMERIC")

        def citation_chunk_precision_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="citation_chunk_precision", value=scores.get("citation_chunk_precision", 0.0), data_type="NUMERIC")

        def citation_chunk_recall_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="citation_chunk_recall", value=scores.get("citation_chunk_recall", 0.0), data_type="NUMERIC")

        def citation_hallucination_evaluator(*, output, **kwargs):
            scores = output.get("scores", {})
            return Evaluation(name="citation_hallucination_rate", value=scores.get("citation_hallucination_rate", 0.0), data_type="NUMERIC")

        run_name = f"{experiment_name} - {time.strftime('%Y-%m-%d %H:%M')}"
        lf_result = lf_client.run_experiment(
            name=run_name,
            description=f"Single-prompt judge evaluation with {model} + chunk_id citation accuracy",
            data=lf_dataset.items,
            task=task_fn,
            evaluators=[
                faithfulness_evaluator,
                answer_relevancy_evaluator,
                context_precision_evaluator,
                context_recall_evaluator,
                citation_evaluator,
                citation_chunk_precision_evaluator,
                citation_chunk_recall_evaluator,
                citation_hallucination_evaluator,
            ],
            max_concurrency=3,
            metadata={"model": model, "judge_type": "single_prompt", "citation_method": "chunk_id"},
        )

        lf_client.flush()

        # Extract scores from lf_result for local state
        item_results = getattr(lf_result, "item_results", [])
        all_scores = []
        for item_result in item_results:
            scores = {}
            for ev in getattr(item_result, "evaluations", []):
                name = getattr(ev, "name", "")
                value = getattr(ev, "value", None)
                if name and value is not None:
                    try:
                        scores[name] = float(value)
                    except (ValueError, TypeError):
                        pass
            all_scores.append(scores)

        eval_latency_ms = int((time.monotonic() - eval_start) * 1000)
        logger.info(f"Langfuse experiment completed: {len(all_scores)} items in {eval_latency_ms}ms")
        logger.info(f"Scores logged to Langfuse run: {run_name}")
    except Exception as e:
        logger.error(f"Failed to run Langfuse experiment: {e}")
        raise

    # Compute averages
    metric_totals = {
        "faithfulness": 0.0,
        "answer_relevancy": 0.0,
        "context_precision": 0.0,
        "context_recall": 0.0,
        "citation": 0.0,
        "citation_chunk_precision": 0.0,
        "citation_chunk_recall": 0.0,
        "citation_hallucination_rate": 0.0,
    }
    metric_counts = {k: 0 for k in metric_totals}

    for scores in all_scores:
        for name in metric_totals:
            val = scores.get(name, 0.0)
            if val is not None:
                try:
                    metric_totals[name] += float(val)
                    metric_counts[name] += 1
                except (ValueError, TypeError):
                    pass

    avg_scores = {}
    for name in metric_totals:
        if metric_counts[name] > 0:
            val = metric_totals[name] / metric_counts[name]
            if math.isnan(val) or math.isinf(val):
                val = 0.0
            avg_scores[name] = round(val, 4)

    logger.info(f"RAGAS experiment completed: {len(all_scores)} items")
    logger.info(f"  Avg scores: {avg_scores}")

    return {
        "experiment_id": experiment_name,
        "experiment_name": experiment_name,
        "dataset_name": dataset_name,
        "status": "completed",
        "total_cases": len(all_scores),
        "latency_ms": eval_latency_ms,
        "model": model,
        "avg_scores": avg_scores,
        "run_name": run_name,
        "item_scores": all_scores,
    }
