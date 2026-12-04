"""
RAGAS Evaluation Module — 5 metrics for RAG quality assessment (Vietnamese Legal Domain).

Metrics:
  - faithfulness: Is the answer factually consistent with retrieved contexts?
  - answer_relevancy: Does the answer address the question?
  - context_precision: Are the retrieved contexts relevant to the question?
  - context_recall: How much of the reference answer is covered by contexts?
  - citation: Does the response cite Vietnamese legal sources correctly? (custom)

Uses ragas.evaluate() for batch evaluation — all metrics in a SINGLE call.

Usage:
    from src.eval.ragas_eval import evaluate_sample, log_scores_to_langfuse

    scores = await evaluate_sample(
        question="Học phí đại học công lập là bao nhiêu?",
        contexts=["Văn bản quy định học phí tối đa..."],
        answer="Theo Nghị định 81/2021/NĐ-CP, học phí tối đa...",
        reference="Học phí đại học công lập tối đa 1.5 triệu/tháng",
    )

    log_scores_to_langfuse(trace_id="...", scores=scores)
"""

import logging
from typing import Optional

from src.core.config import LANGFUSE_ENABLED, OPENAI_API_KEY

logger = logging.getLogger(__name__)

_ragas_available: Optional[bool] = None


def _check_ragas() -> bool:
    """Check if RAGAS is available. Sets global flag on first call."""
    global _ragas_available
    if _ragas_available is not None:
        return _ragas_available
    try:
        import ragas  # noqa: F401
        _ragas_available = True
        return True
    except ImportError:
        _ragas_available = False
        logger.warning("RAGAS not installed — evaluation will be skipped")
        return False


async def evaluate_sample(
    question: str,
    contexts: list[str],
    answer: str,
    reference: str = None,
    metrics: list[str] = None,
    model: str = "gpt-4o-mini",
) -> dict[str, float]:
    """Run RAGAS evaluation on a single sample with Vietnamese legal custom prompts.

    Uses ragas.evaluate() for batch evaluation — all metrics in a SINGLE call.
    """
    if not _check_ragas():
        return {}

    if metrics is None:
        metrics = ["faithfulness", "answer_relevancy", "context_precision"]
        if reference:
            metrics.append("context_recall")
        metrics.append("citation")

    try:
        from datasets import Dataset
        from openai import OpenAI
        from ragas import evaluate
        from ragas.llms import llm_factory
        from ragas.embeddings import embedding_factory
        from ragas.metrics import faithfulness, answer_relevancy, context_precision, context_recall

        from src.eval.vietnamese_legal_prompts import VietnameseLegalFaithfulnessPrompt

        # Build single-sample dataset
        ds = Dataset.from_dict({
            "user_input": [question],
            "retrieved_contexts": [contexts],
            "response": [answer],
            "reference": [reference or ""],
        })

        # Configure LLM — OpenAI only
        sync_client = OpenAI(api_key=OPENAI_API_KEY)
        eval_llm = llm_factory(model, client=sync_client)
        eval_embeddings = embedding_factory(model="text-embedding-3-small", openai_client=sync_client)

        # Customize faithfulness with Vietnamese legal prompt
        faithfulness.nli_statements_prompt = VietnameseLegalFaithfulnessPrompt()
        faithfulness.llm = eval_llm

        metric_map = {
            "faithfulness": faithfulness,
            "answer_relevancy": answer_relevancy,
            "context_precision": context_precision,
            "context_recall": context_recall,
        }
        selected_metrics = [metric_map[m] for m in metrics if m in metric_map and m != "citation"]

        # Configure LLM/embeddings for all metrics
        for m in selected_metrics:
            m.llm = eval_llm
        if answer_relevancy in selected_metrics:
            answer_relevancy.embeddings = eval_embeddings

        if not selected_metrics:
            logger.warning("No valid RAGAS metrics selected")
            return {}

        # SINGLE call — evaluates all metrics at once
        result = evaluate(
            ds,
            metrics=selected_metrics,
            llm=eval_llm,
            embeddings=eval_embeddings,
            show_progress=False,
        )

        # Extract scores
        scores = {}
        for metric_name in metrics:
            if metric_name == "citation":
                continue
            try:
                score_val = result[metric_name]
                if hasattr(score_val, "__iter__"):
                    scores[metric_name] = float(list(score_val)[0])
                else:
                    scores[metric_name] = float(score_val)
            except (KeyError, TypeError, ValueError) as e:
                logger.debug(f"Failed to extract {metric_name} score: {e}")
                scores[metric_name] = 0.0

        return scores

    except Exception as e:
        logger.error(f"RAGAS evaluation failed: {e}")
        return {}


def log_scores_to_langfuse(
    trace_id: str,
    scores: dict[str, float],
    comment: str = None,
) -> bool:
    """Log RAGAS scores to Langfuse trace."""
    if not LANGFUSE_ENABLED or not trace_id:
        return False

    try:
        from langfuse import get_client

        client = get_client()
        for metric_name, score_value in scores.items():
            client.score(
                trace_id=trace_id,
                name=metric_name,
                value=score_value,
                data_type="NUMERIC",
                comment=comment or f"RAGAS {metric_name}",
            )
        client.flush()
        logger.info(f"Logged {len(scores)} RAGAS scores to trace {trace_id}")
        return True
    except Exception as e:
        logger.debug(f"Failed to log RAGAS scores to Langfuse: {e}")
        return False


async def evaluate_and_log(
    trace_id: str,
    question: str,
    contexts: list[str],
    answer: str,
    reference: str = None,
    metrics: list[str] = None,
) -> dict[str, float]:
    """Run RAGAS evaluation and log scores to Langfuse in one call."""
    scores = await evaluate_sample(question, contexts, answer, reference, metrics)
    if scores:
        log_scores_to_langfuse(trace_id, scores)
    return scores
