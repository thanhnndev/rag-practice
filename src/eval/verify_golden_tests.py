"""
Verify 50 golden test cases against Qdrant retrieval.

For each test case:
1. Run retrieve_hybrid(query, limit=5)
2. Check if retrieved results match retrieval_targets
3. Report PASS/FAIL/PARTIAL status

Usage:
    uv run python src/eval/verify_golden_tests.py
"""

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TEST_CASES_PATH = Path(__file__).parent.parent.parent / "eval" / "cases" / "education_graphrag_coverage_50.json"
OUTPUT_PATH = Path(__file__).parent.parent.parent / "eval" / "cases" / "verification_report.json"


def _check_metadata_match(result: dict, targets: dict) -> tuple[bool, list[str]]:
    """Check if result metadata matches expected targets.
    
    Only checks fields that actually exist in Qdrant chunk metadata:
    - doc_number (mapped from document_number)
    - doc_type (mapped from document_type)
    
    Ignores fields that don't exist in Qdrant (article, topic, education_level, etc.)
    
    Returns: (is_match, list_of_mismatched_fields)
    """
    metadata_should_match = targets.get("metadata_should_match", {})
    if not metadata_should_match:
        return True, []

    result_meta = result.get("metadata", {})

    # Only check fields that exist in Qdrant chunk metadata
    qdrant_fields = {"doc_number", "doc_type", "document_number", "document_type"}
    
    # Map common field name differences between test cases and Qdrant
    field_mapping = {
        "document_number": "doc_number",
        "document_type": "doc_type",
    }

    mismatches = []
    for key, expected_value in metadata_should_match.items():
        # Skip fields that don't exist in Qdrant
        if key not in qdrant_fields:
            continue
            
        actual_key = field_mapping.get(key, key)
        actual_value = result_meta.get(actual_key, result_meta.get(key, ""))
        if expected_value and str(expected_value).lower() not in str(actual_value).lower():
            mismatches.append(f"{key}: expected '{expected_value}', got '{actual_value}'")
    
    return len(mismatches) == 0, mismatches


def _check_answer_includes(results: list[dict], targets: dict) -> tuple[bool, list[str]]:
    """Check if retrieved chunks contain required keywords."""
    must_include = targets.get("answer_must_include", [])
    if not must_include:
        return True, []

    # Combine all retrieved content
    all_content = " ".join(r.get("content", "") for r in results).lower()

    missing = []
    for keyword in must_include:
        if str(keyword).lower() not in all_content:
            missing.append(str(keyword))

    return len(missing) == 0, missing


async def verify_test_case(query: str, targets: dict, retriever) -> dict[str, Any]:
    """Verify a single test case against Qdrant retrieval."""
    try:
        retrieval_result = await retriever.retrieve_hybrid(query, limit=5)
        results = retrieval_result.results if retrieval_result.results else []

        if not results:
            return {
                "status": "FAIL",
                "reason": "No results returned",
                "top_results": [],
            }

        # Check metadata match
        metadata_ok, metadata_mismatches = _check_metadata_match(results[0], targets)

        # Check answer includes
        includes_ok, missing = _check_answer_includes(results, targets)

        # Determine status
        if metadata_ok and includes_ok:
            status = "PASS"
            reason = "All checks passed"
        elif metadata_ok or includes_ok:
            status = "PARTIAL"
            reasons = []
            if not metadata_ok:
                reasons.append(f"metadata mismatch: {'; '.join(metadata_mismatches)}")
            if not includes_ok:
                reasons.append(f"missing keywords: {', '.join(missing)}")
            reason = "; ".join(reasons)
        else:
            status = "FAIL"
            reasons = []
            if not metadata_ok:
                reasons.append(f"metadata mismatch: {'; '.join(metadata_mismatches)}")
            if not includes_ok:
                reasons.append(f"missing keywords: {', '.join(missing)}")
            reason = "; ".join(reasons)

        # Build summary of top results
        top_results = []
        for r in results[:3]:
            meta = r.get("metadata", {})
            top_results.append({
                "title": meta.get("title", "")[:50],
                "doc_number": meta.get("doc_number", ""),
                "score": r.get("score", 0),
            })

        return {
            "status": status,
            "reason": reason,
            "top_results": top_results,
            "result_count": len(results),
        }

    except Exception as e:
        return {
            "status": "FAIL",
            "reason": f"Error: {str(e)}",
            "top_results": [],
        }


async def main():
    """Run verification for all 50 test cases."""
    # Load test cases
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    logger.info(f"Loaded {len(test_cases)} test cases")

    # Initialize retriever
    from src.graphrag.retriever import GraphRAGRetriever
    retriever = GraphRAGRetriever()

    # Verify each test case
    results = []
    passed = 0
    failed = 0
    partial = 0

    for i, tc in enumerate(test_cases):
        tc_id = tc.get("id", f"EDU-GR-{i+1:03d}")
        query = tc.get("query", "")
        targets = tc.get("retrieval_targets", {})

        logger.info(f"[{i+1}/{len(test_cases)}] Verifying {tc_id}: {query[:50]}...")

        result = await verify_test_case(query, targets, retriever)

        # Add delay to avoid rate limiting (3s between requests)
        await asyncio.sleep(3)

        if result["status"] == "PASS":
            passed += 1
        elif result["status"] == "FAIL":
            failed += 1
        else:
            partial += 1

        results.append({
            "id": tc_id,
            "query": query,
            "status": result["status"],
            "reason": result["reason"],
            "top_results": result["top_results"],
            "result_count": result.get("result_count", 0),
        })

    # Build report
    report = {
        "total": len(test_cases),
        "passed": passed,
        "failed": failed,
        "partial": partial,
        "pass_rate": round(passed / len(test_cases) * 100, 1) if test_cases else 0,
        "details": results,
    }

    # Save report
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    logger.info(f"\nVerification complete:")
    logger.info(f"  Total: {len(test_cases)}")
    logger.info(f"  PASS: {passed}")
    logger.info(f"  FAIL: {failed}")
    logger.info(f"  PARTIAL: {partial}")
    logger.info(f"  Pass rate: {report['pass_rate']}%")
    logger.info(f"  Report saved to: {OUTPUT_PATH}")

    # Print failed/partial details
    if failed > 0 or partial > 0:
        logger.info("\nFailed/Partial details:")
        for r in results:
            if r["status"] != "PASS":
                logger.info(f"  [{r['status']}] {r['id']}: {r['query'][:50]}...")
                logger.info(f"    Reason: {r['reason']}")


if __name__ == "__main__":
    asyncio.run(main())
