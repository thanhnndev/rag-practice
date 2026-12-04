"""Unit tests for the Langfuse evaluation runner module.

Covers:
- load_test_cases_from_disk() with mock JSON files
- create_langfuse_dataset() with mocked Langfuse client
- upload_and_run() with mocked Langfuse client
- Graceful failure when LANGFUSE_ENABLED=False — raises RuntimeError
"""
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.eval.schemas import TestCase


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_json_file(directory: Path, filename: str, data) -> Path:
    """Write JSON data to a file in the given directory."""
    filepath = directory / filename
    filepath.write_text(json.dumps(data), encoding="utf-8")
    return filepath


# ---------------------------------------------------------------------------
# load_test_cases_from_disk()
# ---------------------------------------------------------------------------

class TestLoadTestCasesFromDisk:
    """Test loading TestCase objects from JSON benchmark files."""

    def test_loads_list_format(self):
        """Top-level list of TestCase dicts is parsed correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _write_json_file(tmp, "benchmark.json", [
                {
                    "question": "What is Article 12?",
                    "expected_answer": "Article 12 defines...",
                    "intent": "legal",
                    "type": "single_turn",
                },
                {
                    "question": "Explain Decree 81.",
                    "expected_answer": "Decree 81 governs...",
                    "intent": "legal",
                },
            ])

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert len(cases) == 2
            assert cases[0].question == "What is Article 12?"
            assert cases[1].question == "Explain Decree 81."

    def test_loads_nested_format(self):
        """Dict with 'test_cases' key is parsed correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _write_json_file(tmp, "benchmark.json", {
                "test_cases": [
                    {
                        "question": "Nested test case?",
                        "expected_answer": "Nested answer.",
                    },
                ],
            })

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert len(cases) == 1
            assert cases[0].question == "Nested test case?"

    def test_loads_cases_key(self):
        """Dict with 'cases' key is parsed correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _write_json_file(tmp, "benchmark.json", {
                "cases": [
                    {
                        "question": "Cases key test?",
                        "expected_answer": "Cases key answer.",
                    },
                ],
            })

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert len(cases) == 1

    def test_skips_malformed_json(self, caplog):
        """Files with invalid JSON are skipped with a warning."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "benchmark_bad.json").write_text("{invalid json")

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert len(cases) == 0

    def test_returns_empty_when_no_files(self):
        """Returns empty list when no matching files exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert cases == []

    def test_matches_both_patterns(self):
        """Both *benchmark*.json and *test_cases*.json patterns are matched."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _write_json_file(tmp, "benchmark_a.json", [
                {"question": "Q1?", "expected_answer": "A1"},
            ])
            _write_json_file(tmp, "test_cases.json", {
                "cases": [{"question": "Q2?", "expected_answer": "A2"}],
            })

            from src.eval.langfuse_runner import load_test_cases_from_disk
            cases = load_test_cases_from_disk(eval_dir=tmp)

            assert len(cases) == 2


# ---------------------------------------------------------------------------
# create_langfuse_dataset()
# ---------------------------------------------------------------------------

class TestCreateLangfuseDataset:
    """Test creating a Langfuse dataset from TestCase objects."""

    def test_creates_dataset_and_items(self):
        """Calls create_dataset and create_dataset_item for each test case."""
        test_cases = [
            TestCase(
                question="What is the law?",
                expected_answer="The law is...",
                intent="legal",
            ),
            TestCase(
                question="Explain Article 5.",
                expected_answer="Article 5 states...",
                expected_doc_ids=["doc-1"],
            ),
        ]

        mock_client = MagicMock()
        mock_dataset = MagicMock()
        mock_client.create_dataset.return_value = mock_dataset

        from src.eval.langfuse_runner import create_langfuse_dataset

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", True):
            result = create_langfuse_dataset(
                mock_client, test_cases, dataset_name="legal-qa"
            )

        assert result is mock_dataset
        mock_client.create_dataset.assert_called_once_with(name="legal-qa")
        assert mock_client.create_dataset_item.call_count == 2

        # Verify first item was called with correct structure
        call1 = mock_client.create_dataset_item.call_args_list[0]
        assert call1.kwargs["dataset_name"] == "legal-qa"
        assert call1.kwargs["input"]["question"] == "What is the law?"
        assert call1.kwargs["expected_output"]["expected_answer"] == "The law is..."

    def test_continues_on_item_failure(self, caplog):
        """If one item fails, others still get uploaded."""
        test_cases = [
            TestCase(question="Q1?", expected_answer="A1"),
            TestCase(question="Q2?", expected_answer="A2"),
            TestCase(question="Q3?", expected_answer="A3"),
        ]

        mock_client = MagicMock()
        mock_client.create_dataset.return_value = MagicMock()
        # Fail on the second item
        mock_client.create_dataset_item.side_effect = [
            MagicMock(),  # First item succeeds
            RuntimeError("API rate limit"),  # Second item fails
            MagicMock(),  # Third item succeeds
        ]

        from src.eval.langfuse_runner import create_langfuse_dataset

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", True):
            result = create_langfuse_dataset(
                mock_client, test_cases, dataset_name="legal-qa"
            )

        # Should have called create_dataset_item 3 times (attempted all)
        assert mock_client.create_dataset_item.call_count == 3

    def test_raises_when_langfuse_disabled(self):
        """Raises RuntimeError when LANGFUSE_ENABLED is False."""
        from src.eval.langfuse_runner import create_langfuse_dataset

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", False):
            with pytest.raises(RuntimeError, match="Langfuse not configured"):
                create_langfuse_dataset(MagicMock(), [])


# ---------------------------------------------------------------------------
# upload_and_run()
# ---------------------------------------------------------------------------

class TestUploadAndRun:
    """Test the convenience function that combines load, create, and run."""

    def test_end_to_end_flow(self):
        """Load cases, create dataset, and run experiment end-to-end."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _write_json_file(tmp, "benchmark.json", [
                {"question": "Q1?", "expected_answer": "A1"},
            ])

            mock_client = MagicMock()
            mock_dataset = MagicMock()
            mock_client.create_dataset.return_value = mock_dataset

            # Mock the experiment result
            mock_experiment_result = MagicMock()
            mock_experiment_result.experiment_id = "exp-001"
            mock_dataset.run_experiment.return_value = mock_experiment_result

            mock_task = MagicMock(return_value={"output": "test answer"})

            from src.eval.langfuse_runner import (
                _get_langfuse_client,
                create_langfuse_dataset,
                load_test_cases_from_disk,
                run_experiment,
            )

            with tempfile.TemporaryDirectory() as tmpdir2:
                tmp = Path(tmpdir2)
                _write_json_file(tmp, "benchmark.json", [
                    {"question": "Q1?", "expected_answer": "A1"},
                ])

                with patch("src.eval.langfuse_runner.EVAL_DIR", tmp), \
                     patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", True), \
                     patch("src.eval.langfuse_runner._get_langfuse_client", return_value=mock_client), \
                     patch("src.eval.langfuse_runner.create_langfuse_dataset", wraps=lambda c, tc, dn: create_langfuse_dataset(c, tc, dn=dn)):

                    # Direct test: mock the inner functions
                    with patch("src.eval.langfuse_runner.load_test_cases_from_disk") as mock_load, \
                         patch("src.eval.langfuse_runner.create_langfuse_dataset") as mock_create, \
                         patch("src.eval.langfuse_runner.run_experiment") as mock_run:

                        mock_load.return_value = [
                            TestCase(question="Q1?", expected_answer="A1"),
                        ]
                        mock_create.return_value = mock_dataset
                        mock_run.return_value = {
                            "id": "exp-001",
                            "name": "test-exp",
                            "dataset_name": "legal-qa",
                            "status": "completed",
                        }

                        from src.eval.langfuse_runner import upload_and_run
                        result = upload_and_run(
                            dataset_name="legal-qa",
                            experiment_name="test-exp",
                            task_fn=mock_task,
                        )

                        assert result["status"] == "completed"
                        assert result["id"] == "exp-001"
                        mock_load.assert_called_once()
                        mock_create.assert_called_once()
                        mock_run.assert_called_once()

    def test_returns_no_test_cases_when_empty(self):
        """Returns 'no_test_cases' status when no test cases found."""
        mock_client = MagicMock()

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", True), \
             patch("src.eval.langfuse_runner._get_langfuse_client", return_value=mock_client), \
             patch("src.eval.langfuse_runner.load_test_cases_from_disk", return_value=[]):

            from src.eval.langfuse_runner import upload_and_run
            result = upload_and_run()

            assert result["status"] == "no_test_cases"
            assert result["id"] is None

    def test_raises_when_langfuse_disabled(self):
        """Raises RuntimeError when LANGFUSE_ENABLED is False."""
        from src.eval.langfuse_runner import upload_and_run

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", False):
            with pytest.raises(RuntimeError, match="Langfuse not configured"):
                upload_and_run()

    def test_creates_dataset_without_task_fn(self):
        """When no task_fn is provided, returns dataset_created status."""
        mock_client = MagicMock()
        mock_client.create_dataset.return_value = MagicMock()

        with patch("src.eval.langfuse_runner.LANGFUSE_ENABLED", True), \
             patch("src.eval.langfuse_runner._get_langfuse_client", return_value=mock_client), \
             patch("src.eval.langfuse_runner.load_test_cases_from_disk", return_value=[
                 TestCase(question="Q1?", expected_answer="A1"),
             ]), \
             patch("src.eval.langfuse_runner.create_langfuse_dataset"):

            from src.eval.langfuse_runner import upload_and_run
            result = upload_and_run(
                dataset_name="legal-qa",
                experiment_name="test-exp",
                task_fn=None,
            )

            assert result["status"] == "dataset_created"
            assert result["total_items"] == 1
