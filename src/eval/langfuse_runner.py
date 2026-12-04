"""Langfuse evaluation runner — bridges local TestCase benchmarks with Langfuse datasets + experiments."""

import glob
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable, List, Optional

from src.core.config import (
    LANGFUSE_ENABLED,
    LANGFUSE_HOST,
    LANGFUSE_PUBLIC_KEY,
    LANGFUSE_SECRET_KEY,
)
from src.eval.schemas import TestCase

logger = logging.getLogger(__name__)

EVAL_DIR = Path(__file__).parent


def _require_langfuse() -> None:
    """Raise RuntimeError if Langfuse is not configured."""
    if not LANGFUSE_ENABLED:
        raise RuntimeError("Langfuse not configured")


def _get_langfuse_client():
    """Create and return a Langfuse client from config."""
    _require_langfuse()
    try:
        from langfuse import Langfuse
    except ImportError:
        raise RuntimeError(
            "langfuse SDK not installed. Install with: pip install langfuse"
        )

    return Langfuse(
        public_key=LANGFUSE_PUBLIC_KEY,
        secret_key=LANGFUSE_SECRET_KEY,
        host=LANGFUSE_HOST,
    )


def load_test_cases_from_disk(
    pattern: str = "*benchmark*.json",
    eval_dir: Optional[Path] = None,
) -> List[TestCase]:
    """Scan eval directory for JSON benchmark files and parse into TestCase models.

    Matches files matching *benchmark*.json or *test_cases*.json patterns.
    Handles both a list of TestCase dicts at the top level and a dict with a
    "test_cases" or "cases" key.

    Args:
        pattern: Glob pattern for benchmark files.
        eval_dir: Directory to scan. Defaults to src/eval/.

    Returns:
        List of TestCase instances.
    """
    target_dir = eval_dir or EVAL_DIR
    all_cases: List[TestCase] = []

    # Collect matching files from both patterns
    benchmark_files = list(target_dir.glob(pattern))
    test_case_files = list(target_dir.glob("*test_cases*.json"))
    seen_paths = set()
    all_files = []
    for f in benchmark_files + test_case_files:
        if f not in seen_paths:
            seen_paths.add(f)
            all_files.append(f)

    for filepath in sorted(all_files):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(
                "eval_runner_failed_to_load_benchmark",
                extra={
                    "event": "eval_load_failed",
                    "file": str(filepath),
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                },
            )
            continue

        # Normalize: handle list at top level or nested under key
        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            raw_items = data.get("test_cases") or data.get("cases") or []
        else:
            raw_items = []

        for raw in raw_items:
            try:
                case = TestCase.model_validate(raw)
                all_cases.append(case)
            except Exception as e:
                logger.warning(
                    "eval_runner_failed_to_parse_test_case",
                    extra={
                        "event": "eval_parse_failed",
                        "file": str(filepath),
                        "error_type": type(e).__name__,
                    },
                )
                continue

    logger.info(
        "eval_test_cases_loaded",
        extra={
            "event": "eval_load_completed",
            "total": len(all_cases),
            "files_scanned": len(all_files),
        },
    )
    return all_cases


def _test_case_to_langfuse_dict(tc: TestCase) -> dict:
    """Convert a TestCase into Langfuse dataset item format.

    Maps to: {"input": {"question": ...}, "expected_output": {"expected_answer": ...}}
    Handles all optional fields gracefully.
    """
    input_data: dict[str, Any] = {}
    if tc.question is not None:
        input_data["question"] = tc.question
    if tc.intent is not None:
        input_data["intent"] = tc.intent
    if tc.type is not None:
        input_data["type"] = tc.type
    if tc.turns is not None:
        input_data["turns"] = tc.turns
    if tc.context_first is not None:
        input_data["context_first"] = tc.context_first
    if tc.evaluation_criteria is not None:
        input_data["evaluation_criteria"] = tc.evaluation_criteria

    expected_output: dict[str, Any] = {}
    if tc.expected_answer is not None:
        expected_output["expected_answer"] = tc.expected_answer
    if tc.expected_doc_ids:
        expected_output["expected_doc_ids"] = tc.expected_doc_ids
    if tc.expected_response_contains:
        expected_output["expected_response_contains"] = tc.expected_response_contains
    if tc.reference_doc is not None:
        expected_output["reference_doc"] = tc.reference_doc
    if tc.supporting_excerpt is not None:
        expected_output["supporting_excerpt"] = tc.supporting_excerpt

    metadata: dict[str, Any] = {}
    if tc.category is not None:
        metadata["category"] = tc.category
    if tc.chunk_breadcrumb is not None:
        metadata["chunk_breadcrumb"] = tc.chunk_breadcrumb
    if tc.chunk_hash is not None:
        metadata["chunk_hash"] = tc.chunk_hash
    if tc.confidence_threshold is not None:
        metadata["confidence_threshold"] = tc.confidence_threshold

    result: dict[str, Any] = {
        "input": input_data if input_data else {"question": ""},
        "expected_output": expected_output,
    }
    if metadata:
        result["metadata"] = metadata

    return result


def create_langfuse_dataset(
    langfuse_client: Any,
    test_cases: List[TestCase],
    dataset_name: str = "legal-qa",
) -> Any:
    """Create a Langfuse dataset and populate it with test cases.

    Args:
        langfuse_client: Langfuse client instance.
        test_cases: List of TestCase instances to upload.
        dataset_name: Name for the Langfuse dataset.

    Returns:
        The created Langfuse dataset object.
    """
    _require_langfuse()

    start = time.monotonic()

    # Create the dataset (idempotent — returns existing if already exists)
    dataset = langfuse_client.create_dataset(name=dataset_name)

    # Upload each test case as a dataset item
    created_count = 0
    for tc in test_cases:
        item_data = _test_case_to_langfuse_dict(tc)
        try:
            langfuse_client.create_dataset_item(
                dataset_name=dataset_name,
                input=item_data["input"],
                expected_output=item_data["expected_output"],
                metadata=item_data.get("metadata"),
            )
            created_count += 1
        except Exception as e:
            logger.warning(
                "eval_dataset_item_failed",
                extra={
                    "event": "eval_item_failed",
                    "dataset_name": dataset_name,
                    "error_type": type(e).__name__,
                },
            )
            continue

    latency_ms = int((time.monotonic() - start) * 1000)

    logger.info(
        "eval_dataset_created",
        extra={
            "event": "eval_dataset_created",
            "dataset_name": dataset_name,
            "total": created_count,
            "latency_ms": latency_ms,
        },
    )

    return dataset


def run_experiment(
    langfuse_client: Any,
    dataset_name: str,
    experiment_name: str,
    task_fn: Callable[[dict], Any],
    evaluators: Optional[list] = None,
    max_concurrency: int = 5,
) -> dict:
    """Run an experiment on a Langfuse dataset.

    Args:
        langfuse_client: Langfuse client instance.
        dataset_name: Name of the dataset to run against.
        experiment_name: Name for this experiment run.
        task_fn: Function that receives a dataset item dict and returns the agent's answer.
        evaluators: Optional list of evaluator functions.
        max_concurrency: Max concurrent experiment runs to avoid rate limiting.

    Returns:
        Dict with experiment metadata (id, name, dataset_name, status).
    """
    _require_langfuse()

    start = time.monotonic()

    logger.info(
        "eval_experiment_started",
        extra={
            "event": "eval_experiment_started",
            "experiment_name": experiment_name,
            "dataset_name": dataset_name,
            "max_concurrency": max_concurrency,
        },
    )

    try:
        dataset = langfuse_client.get_dataset(dataset_name)

        def task(*, item, **kwargs):
            return task_fn({
                "id": item.id,
                "input": item.input,
                "expected_output": item.expected_output,
                "metadata": item.metadata,
            })

        result = dataset.run_experiment(
            name=experiment_name,
            task=task,
            evaluators=evaluators or [],
            max_concurrency=max_concurrency,
        )

        latency_ms = int((time.monotonic() - start) * 1000)

        logger.info(
            "eval_experiment_completed",
            extra={
                "event": "eval_experiment_completed",
                "experiment_name": experiment_name,
                "dataset_name": dataset_name,
                "latency_ms": latency_ms,
            },
        )

        return {
            "id": getattr(result, "experiment_id", None) or experiment_name,
            "name": experiment_name,
            "dataset_name": dataset_name,
            "status": "completed",
        }
    except Exception as e:
        logger.error(
            "eval_experiment_failed",
            extra={
                "event": "eval_experiment_failed",
                "experiment_name": experiment_name,
                "dataset_name": dataset_name,
                "error_type": type(e).__name__,
                "error_message": str(e),
            },
        )
        raise


def upload_and_run(
    dataset_name: str = "legal-qa",
    experiment_name: Optional[str] = None,
    task_fn: Optional[Callable[[dict], Any]] = None,
    max_concurrency: int = 5,
) -> dict:
    """Convenience function: load test cases from disk, create dataset, run experiment.

    Args:
        dataset_name: Name for the Langfuse dataset.
        experiment_name: Name for the experiment run. Defaults to auto-generated.
        task_fn: Function to run on each dataset item. If None, returns dataset metadata only.
        max_concurrency: Max concurrent runs.

    Returns:
        Dict with experiment metadata.
    """
    _require_langfuse()

    client = _get_langfuse_client()

    # Load test cases
    test_cases = load_test_cases_from_disk()
    if not test_cases:
        logger.warning(
            "eval_no_test_cases_found",
            extra={
                "event": "eval_no_test_cases",
                "dataset_name": dataset_name,
            },
        )
        return {
            "id": None,
            "name": experiment_name or f"{dataset_name}-exp",
            "dataset_name": dataset_name,
            "status": "no_test_cases",
        }

    # Create dataset
    create_langfuse_dataset(client, test_cases, dataset_name=dataset_name)

    # Run experiment if task_fn provided
    if task_fn is not None:
        exp_name = experiment_name or f"{dataset_name}-exp-{int(time.time())}"
        return run_experiment(
            client,
            dataset_name=dataset_name,
            experiment_name=exp_name,
            task_fn=task_fn,
            max_concurrency=max_concurrency,
        )

    return {
        "id": None,
        "name": experiment_name or dataset_name,
        "dataset_name": dataset_name,
        "status": "dataset_created",
        "total_items": len(test_cases),
    }
