"""
Upload updated test cases to Langfuse dataset with full reference answers.

Creates a new dataset version (e.g., edu-coverage-v3) with the updated
expected_answer field containing full reference answers for RAGAS evaluation.
"""

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.core.config import LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY


def upload_test_cases_to_langfuse(
    test_cases_path: str = "eval/cases/education_graphrag_coverage_50.json",
    dataset_name: str = "edu-coverage-v3",
):
    """Upload test cases to Langfuse dataset."""
    try:
        from langfuse import Langfuse
    except ImportError:
        print("ERROR: langfuse SDK not installed")
        return

    client = Langfuse(
        public_key=LANGFUSE_PUBLIC_KEY,
        secret_key=LANGFUSE_SECRET_KEY,
        host=LANGFUSE_HOST,
    )

    # Load test cases
    with open(test_cases_path, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    print(f"Loaded {len(test_cases)} test cases from {test_cases_path}")

    # Check if dataset exists
    existing_dataset = None
    try:
        existing_dataset = client.get_dataset(dataset_name)
    except Exception:
        pass

    if existing_dataset and existing_dataset.items:
        print(f"Dataset '{dataset_name}' already exists with {len(existing_dataset.items)} items")
        print("Deleting existing dataset to recreate with updated reference answers...")
        try:
            import httpx
            with httpx.Client(timeout=10.0) as http_client:
                resp = http_client.delete(
                    f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}",
                    auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
                )
                print(f"Delete response: {resp.status_code}")
        except Exception as e:
            print(f"Warning: Could not delete existing dataset: {e}")

    # Create dataset
    print(f"Creating dataset: {dataset_name}")
    client.create_dataset(
        name=dataset_name,
        description=f"RAGAS evaluation dataset — {len(test_cases)} cases with full reference answers (Vietnamese legal domain)"
    )

    # Upload items
    uploaded = 0
    for tc in test_cases:
        question = tc.get("query", "")
        rt = tc.get("retrieval_targets", {})
        expected_answer = rt.get("expected_answer", "")

        if not expected_answer:
            # Fallback: build from keywords
            must_include = rt.get("answer_must_include", [])
            evidence = rt.get("evidence_requirements", [])
            parts = []
            if must_include:
                parts.append("Nội dung cần có: " + "; ".join(str(x) for x in must_include))
            if evidence:
                parts.append("Căn cứ: " + "; ".join(str(x) for x in evidence))
            expected_answer = ". ".join(parts).strip()

        client.create_dataset_item(
            dataset_name=dataset_name,
            input={"question": question},
            expected_output={
                "expected_answer": expected_answer,
                "reference_doc": rt.get("metadata_should_match", {}).get("document_number", ""),
                "supporting_excerpt": "; ".join(rt.get("evidence_requirements", [])),
            },
            metadata={
                "category": "coverage",
                "difficulty": tc.get("difficulty", ""),
                "intent_type": tc.get("intent_type", ""),
                "case_id": tc.get("id", ""),
            },
        )
        uploaded += 1
        if uploaded % 10 == 0:
            print(f"  Uploaded {uploaded}/{len(test_cases)} items...")

    client.flush()
    print(f"Successfully uploaded {uploaded} items to dataset '{dataset_name}'")
    print(f"Dataset URL: {LANGFUSE_HOST}/datasets/{dataset_name}")


if __name__ == "__main__":
    upload_test_cases_to_langfuse()
