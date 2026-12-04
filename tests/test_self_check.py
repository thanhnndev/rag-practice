"""The online faithfulness check: when it runs, what it records, and that it never breaks a chat."""
import asyncio

import pytest

from src.core import config
from src.services import self_check


class _Trace:
    trace_id = "trace-1"
    context = {"trace_id": "trace-1", "parent_span_id": "root"}


@pytest.fixture
def scores(monkeypatch):
    recorded = []
    monkeypatch.setattr(config, "SELF_CHECK_ENABLED", True)
    monkeypatch.setattr(self_check, "score_trace_by_id",
                        lambda trace_id, name, value, comment=None: recorded.append((trace_id, name, value, comment)))
    return recorded


def _run(contexts, answer="Câu trả lời", trace=None):
    async def scenario():
        task = self_check.schedule_faithfulness_check("Câu hỏi", contexts, answer, trace or _Trace())
        if task:
            await task
        return task

    return asyncio.run(scenario())


def test_score_is_recorded_on_the_request_trace(scores, monkeypatch):
    seen = {}

    def judge(question, context, answer):
        seen["context"] = context
        return 0.5, "thiếu căn cứ", {}

    monkeypatch.setattr(self_check, "judge_faithfulness", judge)
    _run(["Điều 1", "Điều 2"])

    assert seen["context"] == "Điều 1\n\nĐiều 2"
    assert scores == [("trace-1", "faithfulness", 0.5, "thiếu căn cứ")]


@pytest.mark.parametrize("contexts, answer", [([], "Xin chào"), (["Điều 1"], "  ")])
def test_nothing_to_check_is_skipped(scores, contexts, answer):
    assert _run(contexts, answer) is None
    assert scores == []


def test_disabled_or_untraced_requests_are_skipped(scores, monkeypatch):
    class Untraced:
        trace_id, context = None, None

    assert _run(["Điều 1"], trace=Untraced()) is None
    monkeypatch.setattr(config, "SELF_CHECK_ENABLED", False)
    assert _run(["Điều 1"]) is None


def test_judge_failure_is_swallowed(scores, monkeypatch):
    def broken(*_):
        raise ValueError("not json")

    monkeypatch.setattr(self_check, "judge_faithfulness", broken)
    _run(["Điều 1"])
    assert scores == []
