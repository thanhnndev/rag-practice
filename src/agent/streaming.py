"""
Streaming chat turn: loads the session, runs the Pydantic AI agent and delivers
tokens and tool events as an async generator for the SSE endpoints.

The generator yields:
  - ``str``  — a piece of the answer
  - ``dict`` — ``{"type": "tool_call_start", "tool", "args"}`` or
               ``{"type": "tool_call_result", "tool", "result"}``
  - ``None`` — end of stream (always last)

Observability:
- event='streaming_start' — logged when processing begins
- event='streaming_complete' — logged after the run, includes turn_count, token_count
- event='streaming_error' — logged when an exception occurs
- event='tool_call' / 'tool_call_result' — logged per tool invocation

Note: message content and tokens are NEVER logged.
"""

import asyncio
import logging
import re
import time
from typing import AsyncGenerator, Awaitable, Callable, Optional, Union

import tiktoken
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.usage import RunUsage, UsageLimits
from sqlalchemy.orm import Session

from src.core.guardrails import normalize_citation
from src.core.langfuse_tracing import get_trace_id, span_context, trace_attributes
from src.db.models import MessageRole

from .agent import PRE_SEARCH_CALL_ID, AgentDeps, LegalAgent, to_model_messages
from .sessions import add_message, get_messages
from .tools import SEARCH_TOOL_NAME, _sanitize_search_query, async_execute_tool

logger = logging.getLogger(__name__)

MAX_HISTORY_TURNS = 8
TURN_LIMIT_MESSAGE = "Xin lỗi, tôi chưa hoàn tất được câu trả lời. Vui lòng đặt câu hỏi cụ thể hơn."

StreamItem = Union[str, dict]
Emit = Callable[[StreamItem], Awaitable[None]]

_END = object()


# --- Token accounting ------------------------------------------------------

def _count_tokens_via_tiktoken(prompt: list[str], completion: str) -> dict:
    """Estimate token usage when the provider reports none."""
    encoding = tiktoken.get_encoding("cl100k_base")
    prompt_tokens = sum(len(encoding.encode(text)) for text in prompt if text)
    completion_tokens = len(encoding.encode(completion)) if completion else 0
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }


def _token_metrics(usage: RunUsage, prompt: list[str], completion: str) -> dict:
    if usage.input_tokens or usage.output_tokens:
        return {
            "prompt_tokens": usage.input_tokens,
            "completion_tokens": usage.output_tokens,
            "total_tokens": usage.input_tokens + usage.output_tokens,
        }
    return _count_tokens_via_tiktoken(prompt, completion)


def _truncate_str_to_budget(text: str, budget: int = 2000) -> str:
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode(text)
    if len(tokens) <= budget:
        return text
    truncated = encoding.decode(tokens[:budget])
    last_newline = truncated.rfind("\n")
    if last_newline > len(truncated) // 2:
        truncated = truncated[:last_newline]
    return truncated + "\n[Kết quả đã được cắt ngắn để tiết kiệm dung lượng.]"


def _norm_user_text(s: str | None) -> str:
    """Match client trim + ignore trivial whitespace drift across DB round-trip."""
    if not s:
        return ""
    return " ".join(s.replace("\r\n", "\n").split())


# --- Follow-up queries -----------------------------------------------------

_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_DOC_TYPE_KEYWORDS = [
    "luật", "nghị định", "thông tư", "quyết định", "chỉ thị",
    "nghị quyết", "công văn", "văn bản hợp nhất", "hiến pháp",
]
_CONTINUATION_RE = re.compile(r"\b(vậy còn|thế còn|còn|thì sao|thế nào|ra sao)\b", re.IGNORECASE)
_FOLLOWUP_DOC_RE = re.compile(r"\b(luật|nghị định|thông tư|quyết định)\b", re.IGNORECASE)
_FOLLOWUP_TOPIC_RE = re.compile(
    r"\b(học phí|tuyển sinh|bằng cấp|giáo viên|lương|phụ cấp)\b", re.IGNORECASE
)


def _extract_years(text: str) -> list[str]:
    return _YEAR_RE.findall(text)


def _extract_doc_types(text: str) -> list[str]:
    text_lower = text.lower()
    return [kw for kw in _DOC_TYPE_KEYWORDS if kw in text_lower]


def _is_followup(text: str) -> bool:
    """A short query that only makes sense together with the previous one."""
    words = len(text.split())
    if words > 8:
        return False
    if _CONTINUATION_RE.search(text):
        return True
    return words <= 4 and bool(_YEAR_RE.search(text) or _FOLLOWUP_DOC_RE.search(text))


def _enrich_followup_query(followup: str, prev_query: str) -> str:
    """Smart follow-up enrichment: REPLACE conflicting entities instead of
    concatenating.

    Rules (applied in order):
    1. If follow-up contains a year AND prev_query contains a year → replace
       the year in prev_query with the follow-up year(s)
    2. If follow-up contains a doc type AND prev_query contains a doc type →
       replace the doc type in prev_query with the follow-up doc type(s)
    3. Otherwise → keep prev_query topic + append followup
    """
    followup_sanitized = _sanitize_search_query(followup)
    followup_years = _extract_years(followup_sanitized)
    prev_years = _extract_years(prev_query)
    followup_doc_types = _extract_doc_types(followup_sanitized)
    prev_doc_types = _extract_doc_types(prev_query)

    result = prev_query

    # Rule 1: Replace years
    if followup_years and prev_years:
        # Remove all years from prev_query, then add follow-up years
        result = _YEAR_RE.sub("", result).strip()
        result = f"{result} {' '.join(followup_years)}"

    # Rule 2: Replace doc types
    if followup_doc_types and prev_doc_types:
        # Remove prev doc types from result, then add full sanitized follow-up
        result_lower = result.lower()
        for prev_dt in prev_doc_types:
            idx = result_lower.find(prev_dt)
            if idx >= 0:
                result = result[:idx] + result[idx + len(prev_dt):]
        result = f"{followup_sanitized} {result.strip()}"

    # Rule 3: Append followup (only if no replacement happened)
    if not followup_years and not followup_doc_types:
        result = f"{prev_query} {followup_sanitized}"

    return " ".join(result.split())  # Normalize whitespace


def _resolve_followup(user_input: str, previous: list[str]) -> str:
    """Build the search query for a follow-up from the earlier user questions."""
    base = ""
    for message in previous:
        if base and _is_followup(message):
            base = _enrich_followup_query(message, base)
        else:
            base = _sanitize_search_query(message)
    if not base or _norm_user_text(previous[-1]) == _norm_user_text(user_input):
        return user_input
    return _enrich_followup_query(user_input, base)


def _needs_followup_search(user_input: str) -> bool:
    """Follow-ups naming a document type or legal topic are searched even if the router
    called them non-legal. A bare year is too ambiguous: let the model ask."""
    if len(user_input.split()) > 8:
        return False
    return bool(_FOLLOWUP_DOC_RE.search(user_input) or _FOLLOWUP_TOPIC_RE.search(user_input))


def _intent_labels(pre_routed: Optional[dict]) -> set[str]:
    intent = pre_routed.get("intent") if pre_routed else None
    if intent is None:
        return set()
    return {
        str(getattr(intent, "name", intent)).upper(),
        str(getattr(intent, "value", intent)).upper(),
    }


# --- Agent event handling --------------------------------------------------

class _ToolEvents:
    """Emit tool events as strict start/result pairs.

    Pydantic AI may run several tool calls at once, while the web client pairs each
    result with the most recently started call.
    """

    def __init__(self, emit: Emit):
        self._emit = emit
        self._pending: list[dict] = []

    async def _start(self, call: dict) -> None:
        await self._emit({"type": "tool_call_start", "tool": call["tool"], "args": call["args"]})

    async def call(self, part: ToolCallPart) -> None:
        try:
            args = part.args_as_dict()
        except Exception:
            args = {}
        call = {"id": part.tool_call_id, "tool": part.tool_name, "args": args, "result": None}
        self._pending.append(call)
        if len(self._pending) == 1:
            await self._start(call)

    async def result(self, tool_call_id: str, content: str) -> None:
        for call in self._pending:
            if call["id"] == tool_call_id:
                call["result"] = content
        while self._pending and self._pending[0]["result"] is not None:
            done = self._pending.pop(0)
            await self._emit({"type": "tool_call_result", "tool": done["tool"], "result": done["result"]})
            if self._pending:
                await self._start(self._pending[0])


# --- The chat turn ---------------------------------------------------------

def _load_history(db: Session, session_id: str, user_input: str) -> tuple[list[dict], bool]:
    """Return earlier turns (without the current question) and whether it is already stored.

    The web client persists the user turn via POST /sessions/.../messages before
    opening the stream, so the newest stored message is usually the current one.
    """
    stored = get_messages(db, session_id)
    already_stored = bool(
        stored
        and stored[-1].role == MessageRole.user
        and _norm_user_text(stored[-1].content) == _norm_user_text(user_input)
    )
    if already_stored:
        stored = stored[:-1]

    history = [
        {
            "role": msg.role.value if hasattr(msg.role, "value") else str(msg.role),
            "content": msg.content or "",
        }
        for msg in stored
    ]

    # Trim to the last N user turns to prevent context overflow. The current
    # question counts as one of them.
    user_turns = [i for i, m in enumerate(history) if m["role"] == "user"]
    keep = MAX_HISTORY_TURNS - 1
    if len(user_turns) > keep:
        keep_from = user_turns[-keep]
        logger.info(
            "History trimmed",
            extra={"event": "history_trimmed", "removed_messages": keep_from, "session_id": session_id},
        )
        history = history[keep_from:]
    return history, already_stored


def _has_results(result: str) -> bool:
    lowered = result.lower()
    return not any(
        marker in lowered for marker in ("không tìm thấy", "no relevant", "error during search")
    )


async def _run_turn(
    emit: Emit,
    agent: LegalAgent,
    user_input: str,
    session_id: Optional[str],
    db: Optional[Session],
    max_turns: int,
    pre_routed: Optional[dict],
    use_tools: bool,
    span,
) -> None:
    started = time.perf_counter()
    history: list[dict] = []
    if session_id and db is not None:
        history, already_stored = _load_history(db, session_id, user_input)
        if not already_stored:
            add_message(db, session_id, "user", user_input)

    previous_questions = [m["content"] for m in history if m["role"] == "user"]
    intents = _intent_labels(pre_routed)
    force_search = use_tools and bool(intents & {"LEGAL_EDU", "AMBIGUOUS"})
    if (
        not force_search
        and previous_questions
        and "OUT_OF_SCOPE" not in intents
        and _is_followup(user_input)
        and _needs_followup_search(user_input)
    ):
        force_search = use_tools = True
        pre_routed = None  # the router saw the fragment only; let retrieval route again
        logger.info(
            "Follow-up legal query detected — forcing pre-search",
            extra={"event": "followup_legal_search", "session_id": session_id},
        )

    deps = AgentDeps(pre_routed=pre_routed, search_enabled=use_tools)
    messages = to_model_messages(history)
    prompt: Optional[str] = user_input
    tool_timings: dict = {}

    logger.info("Async streaming started", extra={"event": "streaming_start", "session_id": session_id})

    if force_search:
        query = user_input
        if previous_questions and _is_followup(user_input):
            query = _resolve_followup(user_input, previous_questions)
        query = _sanitize_search_query(query)
        args = {"query": query}
        await emit({"type": "tool_call_start", "tool": SEARCH_TOOL_NAME, "args": args})
        tool_start = time.perf_counter()
        result = str(await async_execute_tool(SEARCH_TOOL_NAME, args, pre_routed=pre_routed))
        tool_timings[SEARCH_TOOL_NAME] = round((time.perf_counter() - tool_start) * 1000, 2)
        found = _has_results(result)
        logger.info(
            "Pre-search complete",
            extra={
                "event": "tool_call_result",
                "tool_name": SEARCH_TOOL_NAME,
                "trace_origin": "pre_search",
                "found_results": found,
                "duration_ms": tool_timings[SEARCH_TOOL_NAME],
                "session_id": session_id,
            },
        )
        await emit({"type": "tool_call_result", "tool": SEARCH_TOOL_NAME, "result": result})

        deps.presearch_found = found
        if found:
            context = (
                "Đây là kết quả DUY NHẤT từ cơ sở dữ liệu. "
                "KHÔNG gọi search_legal_knowledge nữa — kết quả đã có ở trên.\n\n"
                f"{_truncate_str_to_budget(result)}"
            )
        else:
            context = (
                "KHÔNG tìm thấy thông tin. "
                "CHỈ thông báo: 'Không tìm thấy thông tin trong cơ sở dữ liệu.' "
                "KHÔNG phân tích, KHÔNG suy luận, KHÔNG gợi ý văn bản khác.\n\n"
                f"{result}"
            )
        # Present the pre-search to the model as a tool call it already made.
        messages += [
            ModelRequest(parts=[UserPromptPart(content=user_input)]),
            ModelResponse(parts=[ToolCallPart(SEARCH_TOOL_NAME, args, tool_call_id=PRE_SEARCH_CALL_ID)]),
            ModelRequest(parts=[ToolReturnPart(SEARCH_TOOL_NAME, context, tool_call_id=PRE_SEARCH_CALL_ID)]),
        ]
        prompt = None

    usage = RunUsage()
    tool_events = _ToolEvents(emit)
    chunks: list[str] = []
    tool_results: list[str] = []
    first_token_ms: Optional[float] = None

    async def emit_text(text: str) -> None:
        nonlocal first_token_ms
        if not text:
            return
        if first_token_ms is None:
            first_token_ms = round((time.perf_counter() - started) * 1000, 2)
        chunks.append(text)
        await emit(text)

    try:
        async with agent.agent.run_stream_events(
            prompt,
            message_history=messages,
            deps=deps,
            usage=usage,
            usage_limits=UsageLimits(request_limit=max_turns),
        ) as events:
            async for event in events:
                if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                    await emit_text(event.part.content)
                elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                    await emit_text(event.delta.content_delta)
                elif isinstance(event, FunctionToolCallEvent):
                    logger.info(
                        "LLM-initiated tool call",
                        extra={
                            "event": "tool_call",
                            "tool_name": event.part.tool_name,
                            "trace_origin": "llm_decided",
                            "session_id": session_id,
                        },
                    )
                    await tool_events.call(event.part)
                elif isinstance(event, FunctionToolResultEvent):
                    content = str(event.part.content)
                    tool_results.append(content)
                    await tool_events.result(event.tool_call_id, content)
    except UsageLimitExceeded:
        logger.warning("max_turns_reached", extra={"turns": max_turns, "session_id": session_id})
        if not chunks:
            await emit_text(TURN_LIMIT_MESSAGE)

    full_text = "".join(chunks)
    prompt_texts = [user_input, *(m["content"] for m in history), *tool_results]
    token_metrics = _token_metrics(usage, prompt_texts, full_text)
    answer = normalize_citation(full_text)

    span.update(
        output=answer,
        metadata={
            **token_metrics,
            "llm_turn_count": usage.requests,
            "llm_first_token_latency_ms": first_token_ms,
            "total_time_ms": round((time.perf_counter() - started) * 1000, 2),
            "tool_timings_ms": tool_timings,
        },
    )
    logger.info(
        "Streaming complete",
        extra={
            "event": "streaming_complete",
            "session_id": session_id,
            "turn_count": usage.requests,
            "token_count": token_metrics["total_tokens"],
        },
    )

    # Persist assistant response (normalized)
    if session_id and db is not None and full_text:
        try:
            add_message(db, session_id, "assistant", answer, token_metrics=token_metrics)
        except Exception as e:
            logger.warning("Failed to persist assistant message: %s", e)


async def agent_stream_generator(
    agent: LegalAgent,
    user_input: str,
    session_id: Optional[str] = None,
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
    max_turns: int = 10,
    pre_routed: Optional[dict] = None,
    use_tools: bool = True,
    run_info: Optional[dict] = None,
    trace_context: Optional[dict] = None,
) -> AsyncGenerator[Optional[StreamItem], None]:
    """Run one chat turn and yield its tokens and tool events, then ``None``.

    The turn runs in a single task of its own, so tracing context and the agent
    run stay intact even if the consumer pulls each item from a different task.
    If ``run_info`` is given, its "trace_id" key receives the Langfuse trace id.
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def worker() -> None:
        try:
            with trace_attributes(user_id=user_id, session_id=session_id, trace_name="chat"):
                async with span_context("agent_stream", input=user_input, as_type="chain",
                                        trace_context=trace_context) as span:
                    if run_info is not None:
                        run_info["trace_id"] = get_trace_id()
                    await _run_turn(
                        queue.put, agent, user_input, session_id, db,
                        max_turns, pre_routed, use_tools, span,
                    )
            await queue.put(_END)
        except Exception as e:
            logger.error(
                "Async streaming error: %s", e,
                extra={"event": "streaming_error", "session_id": session_id},
            )
            await queue.put(e)

    task = asyncio.create_task(worker())
    try:
        while True:
            item = await queue.get()
            if item is _END:
                break
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    yield None
