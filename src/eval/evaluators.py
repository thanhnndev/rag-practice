"""LangSmith-compatible evaluator functions for Vietnamese legal QA scoring.

All evaluators are pure string-based — no LLM calls, no external API dependencies.
Each returns ``{"key": "<metric_name>", "score": <float>}`` with score in [0.0, 1.0].

Designed to work with the ``@traceable``-decorated ``agent.run()`` from
``src.agent.agent`` so that every evaluation example generates a LangSmith trace.
"""

from __future__ import annotations

import re
from typing import Any


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _safe_str(value: Any) -> str:
    """Extract a string from a run output or example input, returning '' on failure."""
    if value is None:
        return ""
    if isinstance(value, dict):
        # run.outputs / example.inputs — try common keys
        for key in ("output", "answer", "response", "text", "content"):
            val = value.get(key)
            if val is not None:
                return str(val)
        # fallback: first string-like value
        for val in value.values():
            if val is not None:
                return str(val)
        return ""
    return str(value)


def _get_run_output(run: Any) -> str:
    """Get the model output string from a LangSmith Run object."""
    outputs = getattr(run, "outputs", None) or {}
    if isinstance(outputs, dict):
        # Try keys that agent.run() may produce
        for key in ("output", "answer", "response", "text", "content", "result"):
            val = outputs.get(key)
            if val is not None:
                return str(val)
    # Fallback: stringify entire outputs
    return _safe_str(outputs)


def _get_example_input(example: Any) -> str:
    """Get the question/input string from a LangSmith Example object."""
    inputs = getattr(example, "inputs", None) or {}
    if isinstance(inputs, dict):
        for key in ("question", "query", "input", "text", "prompt"):
            val = inputs.get(key)
            if val is not None:
                return str(val)
    return _safe_str(inputs)


def _get_expected_answer(example: Any) -> str:
    """Get the reference answer from a LangSmith Example object."""
    outputs = getattr(example, "outputs", None) or {}
    if isinstance(outputs, dict):
        for key in ("answer", "expected", "reference", "response", "text", "content"):
            val = outputs.get(key)
            if val is not None:
                return str(val)
    return _safe_str(outputs)


# ---------------------------------------------------------------------------
# Evaluator 1: answer_relevance
# ---------------------------------------------------------------------------

# Vietnamese legal domain keywords that signal a domain-aware answer
LEGAL_KEYWORDS = [
    "luật", "nghị định", "thông tư", "điều", "khoản", "quy định",
    "văn bản", "pháp luật", "chính phủ", "bộ trưởng", "hiệu trưởng",
    "giáo viên", "học sinh", "sinh viên", "cơ sở giáo dục",
]


def answer_relevance(run: Any, example: Any) -> dict:
    """Score 0–1 based on keyword overlap between answer and question domain.

    Checks for:
    - Presence of Vietnamese legal terms (luật, nghị định, thông tư, điều, khoản)
    - Answer length (too-short answers are penalised)
    - Keyword overlap between the answer and the expected answer
    """
    answer = _get_run_output(run)
    question = _get_example_input(example)
    expected = _get_expected_answer(example)

    # Edge case: empty or missing answer
    if not answer or not answer.strip():
        return {"key": "answer_relevance", "score": 0.0}

    answer_lower = answer.lower()
    answer_len = len(answer.strip())

    # --- Sub-score 1: Legal keyword presence (0–0.4) ---
    legal_hits = sum(1 for kw in LEGAL_KEYWORDS if kw in answer_lower)
    legal_score = min(legal_hits / 4, 1.0) * 0.4  # 4+ keywords → full 0.4

    # --- Sub-score 2: Answer length adequacy (0–0.2) ---
    if answer_len >= 100:
        length_score = 0.2
    elif answer_len >= 50:
        length_score = 0.15
    elif answer_len >= 20:
        length_score = 0.05
    else:
        length_score = 0.0

    # --- Sub-score 3: Keyword overlap with expected answer (0–0.4) ---
    overlap_score = 0.0
    if expected and expected.strip():
        expected_tokens = set(expected.lower().split())
        answer_tokens = set(answer_lower.split())
        if expected_tokens:
            overlap = len(answer_tokens & expected_tokens) / len(expected_tokens)
            overlap_score = min(overlap, 1.0) * 0.4

    total = legal_score + length_score + overlap_score
    return {"key": "answer_relevance", "score": round(min(total, 1.0), 4)}


# ---------------------------------------------------------------------------
# Evaluator 2: legal_citation_present
# ---------------------------------------------------------------------------

# Patterns that signal a legal citation in Vietnamese text
# e.g. "Nghị định 123/2020", "Luật Giáo dục 2019", "Điều 5", "Khoản 2"
CITATION_PATTERNS = [
    r"nghị\s+định\s+\d+",            # Nghị định 01/2023
    r"nghị\s+định\s+số\s*\s*\d+",    # Nghị định số 01
    r"thông\s+tư\s+\d+",             # Thông tư 08/2021
    r"thông\s+tư\s+số\s*\s*\d+",     # Thông tư số 08
    r"luật\s+[^\s]{2,}",             # Luật Giáo dục, Luật Đất đai
    r"điều\s+\d+",                   # Điều 5, Điều 12
    r"điều\s+[a-z0-9]+",             # Điều a, Điều 1a
    r"khoản\s+\d+",                  # Khoản 2, Khoản 3
    r"điểm\s+[a-z]\s*\d*",           # Điểm a, Điểm b1
    r"quyết\s+định\s+\d+",           # Quyết định 123
    r"chỉ\s+thị\s+\d+",              # Chỉ thị 05
]

_COMPILED_CITATION_PATTERNS = [re.compile(p, re.IGNORECASE) for p in CITATION_PATTERNS]


def legal_citation_present(run: Any, example: Any) -> dict:
    """Score 0 or 1 — does the response cite a legal source?

    Binary: 1 if at least one citation pattern is found, 0 otherwise.
    """
    answer = _get_run_output(run)

    if not answer or not answer.strip():
        return {"key": "legal_citation_present", "score": 0.0}

    for pattern in _COMPILED_CITATION_PATTERNS:
        if pattern.search(answer):
            return {"key": "legal_citation_present", "score": 1.0}

    return {"key": "legal_citation_present", "score": 0.0}


# ---------------------------------------------------------------------------
# Evaluator 3: answer_completeness
# ---------------------------------------------------------------------------

def answer_completeness(run: Any, example: Any) -> dict:
    """Score 0–1 based on whether the answer addresses the question with sufficient detail.

    Combines:
    - Response length: >50 chars → 0.5, >20 chars → 0.25, else 0
    - Key-term overlap with expected answer: proportional up to 0.5
    """
    answer = _get_run_output(run)
    expected = _get_expected_answer(example)

    if not answer or not answer.strip():
        return {"key": "answer_completeness", "score": 0.0}

    answer_len = len(answer.strip())

    # --- Length score (0–0.5) ---
    if answer_len >= 50:
        length_score = 0.5
    elif answer_len >= 20:
        length_score = 0.25
    else:
        length_score = 0.0

    # --- Key-term overlap with expected answer (0–0.5) ---
    term_score = 0.0
    if expected and expected.strip():
        expected_tokens = set(expected.lower().split())
        answer_tokens = set(answer.lower().split())
        if expected_tokens:
            overlap = len(answer_tokens & expected_tokens) / len(expected_tokens)
            term_score = min(overlap, 1.0) * 0.5

    total = length_score + term_score
    return {"key": "answer_completeness", "score": round(min(total, 1.0), 4)}
