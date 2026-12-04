"""Tests for evaluation components: evaluators, dataset, and experiment runner.

Verifies:
- Evaluator functions return correct format (key + score in [0, 1])
- Evaluators handle edge cases (empty, None, very long inputs) without crashing
- Dataset script contains >= 20 valid QA pairs with required fields
- Experiment runner handles missing API key and missing langsmith gracefully
"""
import ast
import importlib
import os
import pathlib
import sys
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers — build mock LangSmith objects that evaluators expect
# ---------------------------------------------------------------------------

def _make_run(output: str | None = None) -> MagicMock:
    """Create a mock LangSmith Run with the given output string."""
    run = MagicMock()
    run.outputs = {"output": output} if output is not None else {}
    return run


def _make_example(
    question: str = "Test question?",
    expected_answer: str = "Test answer with luật and Điều 5.",
) -> MagicMock:
    """Create a mock LangSmith Example with inputs and outputs."""
    example = MagicMock()
    example.inputs = {"question": question}
    example.outputs = {"expected_answer": expected_answer}
    return example


def _clear_langsmith_env():
    """Remove LANGSMITH_API_KEY from the current process."""
    os.environ.pop("LANGSMITH_API_KEY", None)


# ---------------------------------------------------------------------------
# T04-1: Evaluator functions produce correct return format
# ---------------------------------------------------------------------------

class TestEvaluatorFormat:
    """Each evaluator returns a dict with 'key' (str) and 'score' (float in [0,1])."""

    def test_answer_relevance_format(self):
        run = _make_run("Theo Luật Giáo dục 2019, điều khoản này quy định...")
        example = _make_example()
        from src.eval.evaluators import answer_relevance
        result = answer_relevance(run, example)
        assert isinstance(result, dict)
        assert "key" in result
        assert "score" in result
        assert isinstance(result["key"], str)
        assert isinstance(result["score"], float)
        assert 0.0 <= result["score"] <= 1.0
        assert result["key"] == "answer_relevance"

    def test_legal_citation_present_format(self):
        run = _make_run("Theo Nghị định 81/2021, Điều 5 khoản 2 quy định...")
        example = _make_example()
        from src.eval.evaluators import legal_citation_present
        result = legal_citation_present(run, example)
        assert isinstance(result, dict)
        assert "key" in result
        assert "score" in result
        assert isinstance(result["key"], str)
        assert isinstance(result["score"], float)
        assert 0.0 <= result["score"] <= 1.0
        assert result["key"] == "legal_citation_present"

    def test_answer_completeness_format(self):
        run = _make_run(
            "Câu trả lời đầy đủ bao gồm nhiều ý: Luật Giáo dục quy định "
            "tại Điều 76 về quyền người học, Nghị định 81 về học phí, "
            "và Thông tư 32 về chương trình phổ thông mới."
        )
        example = _make_example()
        from src.eval.evaluators import answer_completeness
        result = answer_completeness(run, example)
        assert isinstance(result, dict)
        assert "key" in result
        assert "score" in result
        assert isinstance(result["key"], str)
        assert isinstance(result["score"], float)
        assert 0.0 <= result["score"] <= 1.0
        assert result["key"] == "answer_completeness"

    def test_binary_score_for_citation(self):
        """legal_citation_present returns exactly 0.0 or 1.0."""
        from src.eval.evaluators import legal_citation_present

        # With citation → 1.0
        run_with = _make_run("Theo Điều 5 Luật Giáo dục...")
        res_with = legal_citation_present(run_with, _make_example())
        assert res_with["score"] == 1.0

        # Without citation → 0.0
        run_without = _make_run("Học phí được quy định trong văn bản pháp luật.")
        res_without = legal_citation_present(run_without, _make_example())
        assert res_without["score"] == 0.0


# ---------------------------------------------------------------------------
# T04-2: Evaluator edge cases
# ---------------------------------------------------------------------------

class TestEvaluatorEdgeCases:
    """Evaluators must not crash on empty, None, or extreme inputs."""

    def test_empty_response(self):
        """Empty answer string → score 0.0 for all evaluators."""
        run = _make_run("")
        example = _make_example()
        from src.eval.evaluators import (
            answer_completeness,
            answer_relevance,
            legal_citation_present,
        )
        for evaluator in (answer_relevance, legal_citation_present, answer_completeness):
            result = evaluator(run, example)
            assert result["score"] == 0.0, f"{evaluator.__name__} should return 0.0 for empty answer"

    def test_whitespace_only_response(self):
        """Whitespace-only answer → score 0.0."""
        run = _make_run("   \n\t  ")
        example = _make_example()
        from src.eval.evaluators import (
            answer_completeness,
            answer_relevance,
            legal_citation_present,
        )
        for evaluator in (answer_relevance, legal_citation_present, answer_completeness):
            result = evaluator(run, example)
            assert result["score"] == 0.0, f"{evaluator.__name__} should return 0.0 for whitespace-only answer"

    def test_none_run_outputs(self):
        """Run with None outputs → valid scores without crashing."""
        run = MagicMock()
        run.outputs = None
        example = _make_example()
        from src.eval.evaluators import (
            answer_completeness,
            answer_relevance,
            legal_citation_present,
        )
        for evaluator in (answer_relevance, legal_citation_present, answer_completeness):
            result = evaluator(run, example)
            assert isinstance(result, dict)
            assert "key" in result
            assert "score" in result

    def test_very_long_response(self):
        """Very long answer (10k chars) → valid score without crashing."""
        long_answer = "Luật Giáo dục quy định " * 500  # ~12500 chars
        run = _make_run(long_answer)
        example = _make_example()
        from src.eval.evaluators import answer_relevance
        result = answer_relevance(run, example)
        assert isinstance(result["score"], float)
        assert 0.0 <= result["score"] <= 1.0

    def test_none_example_inputs(self):
        """Example with None inputs/outputs → valid scores without crashing."""
        run = _make_run("Some reasonable answer here.")
        example = MagicMock()
        example.inputs = None
        example.outputs = None
        from src.eval.evaluators import (
            answer_completeness,
            answer_relevance,
            legal_citation_present,
        )
        for evaluator in (answer_relevance, legal_citation_present, answer_completeness):
            result = evaluator(run, example)
            assert isinstance(result, dict)
            assert "key" in result
            assert "score" in result

    def test_short_answer_below_threshold(self):
        """Very short answer (< 20 chars) → low but valid score."""
        run = _make_run("Có luật.")
        example = _make_example()
        from src.eval.evaluators import answer_relevance, answer_completeness
        rel = answer_relevance(run, example)
        comp = answer_completeness(run, example)
        # Both should be > 0 because "luật" matches legal keyword
        assert 0.0 <= rel["score"] <= 1.0
        assert 0.0 <= comp["score"] <= 1.0


# ---------------------------------------------------------------------------
# T04-3: Dataset validity — ≥20 QA pairs with required structure
# ---------------------------------------------------------------------------

class TestDatasetValidity:
    """Verify the evaluation dataset script contains valid QA pairs."""

    def test_dataset_script_is_valid_python(self):
        """create_eval_dataset.py must be syntactically valid Python."""
        script_path = pathlib.Path("scripts/create_eval_dataset.py")
        assert script_path.exists(), "scripts/create_eval_dataset.py must exist"
        source = script_path.read_text()
        # Must not raise — validates syntax
        ast.parse(source)

    def test_dataset_has_at_least_20_pairs(self):
        """QA_PAIRS list must contain >= 20 examples."""
        script_path = pathlib.Path("scripts/create_eval_dataset.py")
        source = script_path.read_text()
        tree = ast.parse(source)

        # Find QA_PAIRS assignment — could be Assign or AnnAssign (with type hint)
        qa_pairs_count = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "QA_PAIRS":
                        if isinstance(node.value, ast.List):
                            qa_pairs_count = len(node.value.elts)
            elif isinstance(node, ast.AnnAssign):
                # Handles: QA_PAIRS: list[dict] = [...]
                if isinstance(node.target, ast.Name) and node.target.id == "QA_PAIRS":
                    if node.value and isinstance(node.value, ast.List):
                        qa_pairs_count = len(node.value.elts)
        assert qa_pairs_count >= 20, f"QA_PAIRS has {qa_pairs_count} items, need >= 20"

    def test_each_pair_has_inputs_question(self):
        """Every QA pair must have inputs.question."""
        script_path = pathlib.Path("scripts/create_eval_dataset.py")
        source = script_path.read_text()
        tree = ast.parse(source)

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "QA_PAIRS":
                        if isinstance(node.value, ast.List):
                            for i, item in enumerate(node.value.elts):
                                assert isinstance(item, ast.Dict), f"QA_PAIRS[{i}] is not a dict literal"
                                keys = []
                                for k in item.keys:
                                    if isinstance(k, ast.Constant):
                                        keys.append(k.value)
                                    elif isinstance(k, ast.Str):  # Python 3.7 compat
                                        keys.append(k.s)
                                assert "inputs" in keys, f"QA_PAIRS[{i}] missing 'inputs' key"

    def test_each_pair_has_outputs_expected_answer(self):
        """Every QA pair must have outputs.expected_answer."""
        script_path = pathlib.Path("scripts/create_eval_dataset.py")
        source = script_path.read_text()
        tree = ast.parse(source)

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "QA_PAIRS":
                        if isinstance(node.value, ast.List):
                            for i, item in enumerate(node.value.elts):
                                if isinstance(item, ast.Dict):
                                    keys = []
                                    for k in item.keys:
                                        if isinstance(k, ast.Constant):
                                            keys.append(k.value)
                                        elif isinstance(k, ast.Str):
                                            keys.append(k.s)
                                    assert "outputs" in keys, f"QA_PAIRS[{i}] missing 'outputs' key"

    def test_execute_dataset_script_without_api_key(self):
        """Running create_eval_dataset.py without LANGSMITH_API_KEY exits 0."""
        import subprocess
        env = os.environ.copy()
        env.pop("LANGSMITH_API_KEY", None)
        result = subprocess.run(
            [sys.executable, "scripts/create_eval_dataset.py"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, f"Exit code {result.returncode}, stderr: {result.stderr}"


# ---------------------------------------------------------------------------
# T04-4: Experiment runner graceful degradation
# ---------------------------------------------------------------------------

class TestExperimentRunnerDegradation:
    """run_evaluation.py handles missing dependencies gracefully."""

    def test_missing_api_key_exits_cleanly(self):
        """Without LANGSMITH_API_KEY, script exits 0 with informative message."""
        import subprocess
        env = os.environ.copy()
        env.pop("LANGSMITH_API_KEY", None)
        result = subprocess.run(
            [sys.executable, "scripts/run_evaluation.py"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0
        assert "LANGSMITH_API_KEY is not set" in result.stdout

    def test_missing_langsmith_evaluation_shows_error(self):
        """If langsmith.evaluation is unavailable, script exits 1 with error message."""
        import subprocess
        import tempfile

        # Create a fake langsmith package WITHOUT an 'evaluation' submodule
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_pkg = pathlib.Path(tmpdir) / "langsmith"
            fake_pkg.mkdir()
            (fake_pkg / "__init__.py").write_text("")
            # No langsmith/evaluation — import will fail

            env = os.environ.copy()
            env["LANGSMITH_API_KEY"] = "fake_key_for_test"
            env["PYTHONPATH"] = str(tmpdir)

            result = subprocess.run(
                [sys.executable, "scripts/run_evaluation.py"],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert result.returncode == 1, f"Expected exit 1, got {result.returncode}: stdout={result.stdout} stderr={result.stderr}"
            assert "langsmith.evaluation" in result.stdout or "langsmith.evaluation" in result.stderr

    def test_experiment_runner_is_valid_python(self):
        """run_evaluation.py must be syntactically valid Python."""
        script_path = pathlib.Path("scripts/run_evaluation.py")
        assert script_path.exists(), "scripts/run_evaluation.py must exist"
        source = script_path.read_text()
        ast.parse(source)  # Must not raise

    def test_evaluators_importable_from_init(self):
        """All three evaluators are importable from src.evaluation (backward-compat)."""
        from src.evaluation import (
            answer_completeness,
            answer_relevance,
            legal_citation_present,
        )  # backward-compat import from src/evaluation/__init__.py
        assert callable(answer_relevance)
        assert callable(legal_citation_present)
        assert callable(answer_completeness)
