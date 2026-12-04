"""Online self-check: after a chat answer, an LLM judges whether it is grounded in the retrieved text.

The check runs in the background, so the user never waits for it. Its result is a
``faithfulness`` score (0, 0.5, 1) on the request's Langfuse trace.
"""
import asyncio
import json
import logging
from typing import Optional

from openai import OpenAI

from src.core import config
from src.core.langfuse_tracing import RequestTrace, record_generation, score_trace_by_id, span_context, trace_attributes
from src.core.llm import completion_options, provider_settings

logger = logging.getLogger(__name__)

SCORE_NAME = "faithfulness"
MAX_CONTEXT_CHARS = 24000
MAX_ANSWER_CHARS = 6000

PROMPT = """Bạn kiểm tra câu trả lời của trợ lý pháp luật giáo dục. Trả về JSON.

Câu hỏi: {question}

Ngữ cảnh đã truy xuất:
{context}

Câu trả lời cần kiểm tra:
{answer}

Chấm "faithfulness", chỉ dựa trên ngữ cảnh, không dùng hiểu biết riêng:
- 1: mọi khẳng định pháp lý đều có căn cứ trong ngữ cảnh (hoặc câu trả lời không khẳng định gì).
- 0.5: có chi tiết nhỏ không có căn cứ.
- 0: bịa đặt, trích dẫn điều không có trong ngữ cảnh, hoặc trái với ngữ cảnh.
"reason": một câu giải thích, nêu chi tiết không có căn cứ nếu có.
{{"faithfulness": 0, "reason": ""}}"""

# asyncio keeps only weak references to tasks; hold them until they finish.
_pending: set[asyncio.Task] = set()


def judge_faithfulness(question: str, context: str, answer: str) -> tuple[float, str, dict]:
    """Return (score, reason, token usage). Raises when the judge's reply is unusable."""
    client = OpenAI(**provider_settings(config.DEFAULT_MODEL), timeout=60)
    response = client.chat.completions.create(
        model=config.DEFAULT_MODEL,
        messages=[{"role": "user", "content": PROMPT.format(
            question=question, context=context[:MAX_CONTEXT_CHARS], answer=answer[:MAX_ANSWER_CHARS])}],
        response_format={"type": "json_object"},
        temperature=0,
        **completion_options(config.DEFAULT_MODEL),
    )
    data = json.loads(response.choices[0].message.content)
    score = float(data["faithfulness"])
    if not 0 <= score <= 1:
        raise ValueError(f"faithfulness out of range: {score}")
    usage = {}
    if response.usage:
        usage = {"input": response.usage.prompt_tokens, "output": response.usage.completion_tokens}
    return score, str(data.get("reason", "")), usage


async def check_answer(
    question: str, context: str, answer: str, trace: RequestTrace,
    user_id: Optional[str], session_id: Optional[str],
) -> None:
    """Judge one answer and attach the score to its trace. Never raises."""
    try:
        with trace_attributes(user_id=user_id, session_id=session_id, trace_name="chat"):
            async with span_context("faithfulness_check", input={"question": question, "answer": answer},
                                    as_type="generation", trace_context=trace.context) as span:
                score, reason, usage = await asyncio.to_thread(judge_faithfulness, question, context, answer)
                span.update(output={"faithfulness": score, "reason": reason})
                record_generation(model=config.DEFAULT_MODEL, usage_details=usage)
        score_trace_by_id(trace.trace_id, SCORE_NAME, score, comment=reason)
        logger.info("Self-check complete", extra={"event": "self_check", "faithfulness": score,
                                                  "session_id": session_id})
    except Exception as exc:
        logger.warning("Self-check failed: %s", type(exc).__name__,
                       extra={"event": "self_check_error", "session_id": session_id})


def schedule_faithfulness_check(
    question: str, contexts: list[str], answer: str, trace: RequestTrace,
    user_id: Optional[str] = None, session_id: Optional[str] = None,
) -> Optional[asyncio.Task]:
    """Start the check in the background when there is something to check and somewhere to record it.

    Answers produced without retrieval (greetings, refusals, router replies) are skipped.
    """
    if not (config.SELF_CHECK_ENABLED and trace.trace_id and contexts and answer.strip()):
        return None
    task = asyncio.create_task(
        check_answer(question, "\n\n".join(contexts), answer, trace, user_id, session_id))
    _pending.add(task)
    task.add_done_callback(_pending.discard)
    return task
