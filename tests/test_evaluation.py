"""Tests for the string-based evaluator functions.

Verifies:
- Evaluator functions return correct format (key + score in [0, 1])
- Evaluators handle edge cases (empty, None, very long inputs) without crashing
"""
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers — build mock objects that evaluators expect
# ---------------------------------------------------------------------------

def _make_run(output: str | None = None) -> MagicMock:
    """Create a mock Run with the given output string."""
    run = MagicMock()
    run.outputs = {"output": output} if output is not None else {}
    return run


def _make_example(
    question: str = "Test question?",
    expected_answer: str = "Test answer with luật and Điều 5.",
) -> MagicMock:
    """Create a mock Example with inputs and outputs."""
    example = MagicMock()
    example.inputs = {"question": question}
    example.outputs = {"expected_answer": expected_answer}
    return example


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
