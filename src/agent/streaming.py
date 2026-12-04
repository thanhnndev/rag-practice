"""
Streaming agent generator that wraps the multi-turn agent loop with
token-by-token delivery via SSE-compatible async generator.

Uses AsyncOpenAI to ensure non-blocking streaming.

Observability:
- event='streaming_start' — logged when generator begins processing
- event='streaming_complete' — logged after all turns finish, includes turn_count, token_count
- event='streaming_error' — logged when an exception occurs, includes turn count
- event='tool_call_executed' — logged per tool invocation with tool_name, turn_number

Note: message content and tokens are NEVER logged.
"""

import json
import logging
import asyncio
import re
import time
from typing import AsyncGenerator, Optional

import tiktoken

from sqlalchemy.orm import Session

from .sessions import get_messages, add_message
from .tools import get_tool_schemas, async_execute_tool, _sanitize_search_query
from src.core.llm import completion_options
from src.core.config import LANGFUSE_ENABLED
from src.core.guardrails import normalize_citation
from src.core.langfuse_tracing import (
    is_tracing_enabled,
    span_context,
    get_current_span,
    get_trace_id,
    score_trace,
    observe,
)
from src.db.models import MessageRole

logger = logging.getLogger(__name__)

from .agent import SYSTEM_PROMPT, RESPONSE_PROMPT

# Fallback model for tiktoken when the active model is not supported.
_TIKTOKEN_FALLBACK = "gpt-3.5-turbo-0301"


def _count_tokens_via_tiktoken(messages: list[dict], model: str = _TIKTOKEN_FALLBACK) -> dict:
    """Count tokens from a message list using tiktoken (fallback when provider has no usage metadata)."""
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")
    total = 0
    for msg in messages:
        total += len(encoding.encode(msg.get("role", "")))
        content = msg.get("content")
        if content:
            total += len(encoding.encode(content))
        tc = msg.get("tool_calls")
        if tc:
            for call in tc:
                fn = call.get("function", {})
                total += len(encoding.encode(fn.get("name", "")))
                total += len(encoding.encode(fn.get("arguments", "")))
    return {"prompt_tokens": total, "completion_tokens": 0, "total_tokens": total}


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


_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_DOC_TYPE_KEYWORDS = [
    "luật", "nghị định", "thông tư", "quyết định", "chỉ thị",
    "nghị quyết", "công văn", "văn bản hợp nhất", "hiến pháp",
]


def _extract_years(text: str) -> list[str]:
    return _YEAR_RE.findall(text)


def _extract_doc_types(text: str) -> list[str]:
    text_lower = text.lower()
    return [kw for kw in _DOC_TYPE_KEYWORDS if kw in text_lower]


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


@observe(name="agent_stream", as_type="chain")
async def agent_stream_generator(
    client,
    user_input: str,
    session_id: Optional[str] = None,
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
    max_turns: int = 10,
    pre_routed: dict = None,
    tools: list = None,
) -> AsyncGenerator[Optional[str], None]:
    """
    Async generator that runs the multi-turn agent loop with streaming.
    Uses AsyncOpenAI for direct asynchronous streaming of tokens.
    """
    history: list = []
    history_for_llm: list[dict] = []
    max_history_turns = 8

    # Load persisted turns (see get_messages: most recent window, oldest-first).
    if session_id and db is not None:
        history = get_messages(db, session_id)
        for msg in history:
            m = {
                "role": msg.role.value if hasattr(msg.role, "value") else str(msg.role),
                "content": msg.content or "",
            }
            if msg.tool_calls is not None:
                m["tool_calls"] = msg.tool_calls
            history_for_llm.append(m)

        # Trim history to last N user turns to prevent context overflow.
        # A turn = user message + all subsequent assistant/tool messages up to
        # the next user message.
        user_turn_indices: list[int] = [
            i for i, m in enumerate(history_for_llm) if m["role"] == "user"
        ]
        if len(user_turn_indices) > max_history_turns:
            keep_from = user_turn_indices[-max_history_turns]
            trimmed_count = keep_from
            history_for_llm = history_for_llm[keep_from:]
            logger.info(
                f"History trimmed: removed {trimmed_count} messages, keeping last {max_history_turns} user turns",
                extra={
                    "event": "history_trimmed",
                    "removed_messages": trimmed_count,
                    "kept_turns": max_history_turns,
                    "session_id": session_id,
                },
            )

    # Web client persists the user turn via POST /sessions/.../messages before
    # opening the stream; avoid duplicating it in DB and in the model context.
    user_already_in_history = (
        bool(history)
        and history[-1].role == MessageRole.user
        and _norm_user_text(history[-1].content) == _norm_user_text(user_input)
    )

    # System first, then full thread — required for stable multi-turn behavior.
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history_for_llm]
    if not user_already_in_history:
        messages.append({"role": "user", "content": user_input})

    if session_id and db is not None and not user_already_in_history:
        add_message(db, session_id, "user", user_input)

    tools = tools if tools is not None else get_tool_schemas()
    routed_intent = pre_routed.get("intent") if pre_routed else None
    routed_intent_name = getattr(routed_intent, "name", str(routed_intent)).upper()
    routed_intent_value = getattr(routed_intent, "value", str(routed_intent)).upper()
    force_legal_search = bool(
        tools
        and (
            routed_intent_name in {"LEGAL_EDU", "AMBIGUOUS"}
            or routed_intent_value in {"LEGAL_EDU", "AMBIGUOUS"}
        )
    )

    # Detect follow-up legal queries even when router says non_legal.
    # Only force pre-search if the follow-up has ENOUGH context (doc type
    # + year, or specific topic). Queries with only a year ("2019 thì sao?")
    # are too ambiguous — let the LLM ask for clarification instead.
    if not force_legal_search and tools and history_for_llm:
        prev_user_msgs = [m["content"] for m in history_for_llm if m["role"] == "user"]
        is_short = len(user_input.split()) <= 8
        has_followup_pattern = bool(
            re.search(r"\b(19|20)\d{2}\b", user_input)  # year reference
            or re.search(r"\b(vậy còn|thì sao|thế nào|ra sao|còn)\b", user_input, re.IGNORECASE)
            or re.search(r"\b(luật|nghị định|thông tư|quyết định)\b", user_input, re.IGNORECASE)
        )
        # Only force search if follow-up has doc type context, not just a year
        has_doc_type = bool(
            re.search(r"\b(luật|nghị định|thông tư|quyết định)\b", user_input, re.IGNORECASE)
        )
        has_topic = bool(
            re.search(r"\b(học phí|tuyển sinh|bằng cấp|giáo viên|lương|phụ cấp)\b", user_input, re.IGNORECASE)
        )
        if is_short and has_followup_pattern and prev_user_msgs and (has_doc_type or has_topic):
            force_legal_search = True
            logger.info(
                "Follow-up legal query detected — forcing pre-search",
                extra={
                    "event": "followup_legal_search",
                    "query": user_input,
                    "session_id": session_id,
                },
            )
    full_text = ""
    turn_count = 0
    token_metrics: Optional[dict] = None
    llm_timings: list = []
    tool_timings: dict = {}
    first_token_latency_ms: Optional[float] = None
    _stream_start = time.perf_counter()
    response_prompt_added = False

    logger.info("Async streaming started", extra={"event": "streaming_start", "session_id": session_id})

    try:
        pre_search_had_results: bool = False
        last_search_query: str = ""

        if force_legal_search:
            enriched_query = user_input
            # Smart follow-up enrichment: REPLACE conflicting entities (year,
            # doc type) instead of concatenating. Examples:
            #   Turn 1: "luật giáo dục 2016" → search: luật giáo dục 2016
            #   Turn 2: "2019 thì sao?"   → search: luật giáo dục 2019 (replace year)
            #   Turn 2: "nghị định 123"   → search: nghị định 123 giáo dục (replace doc type)
            if history_for_llm and len(user_input.split()) <= 8:
                prev_user_msgs = [m["content"] for m in history_for_llm if m["role"] == "user"]
                if prev_user_msgs and prev_user_msgs[-1] != user_input:
                    prev_sanitized = _sanitize_search_query(prev_user_msgs[-1])
                    base = last_search_query if last_search_query else prev_sanitized
                    enriched_query = _enrich_followup_query(user_input, base)
            enriched_query = _sanitize_search_query(enriched_query)
            last_search_query = enriched_query
            tool_args = {"query": enriched_query}
            yield {"type": "tool_call_start", "tool": "search_legal_knowledge", "args": tool_args}
            logger.info(
                "Pre-search (force_legal_search=1): calling search_legal_knowledge",
                extra={
                    "event": "tool_call",
                    "tool_name": "search_legal_knowledge",
                    "trace_origin": "pre_search",
                    "trace_turn": 0,
                    "query": enriched_query,
                    "session_id": session_id,
                },
            )
            tool_start = time.perf_counter()
            result = await async_execute_tool("search_legal_knowledge", tool_args, pre_routed=pre_routed)
            tool_ms = round((time.perf_counter() - tool_start) * 1000, 2)
            tool_timings["search_legal_knowledge"] = tool_ms
            found = "không tìm thấy" not in str(result).lower() and "no relevant" not in str(result).lower()
            logger.info(
                "Pre-search complete",
                extra={
                    "event": "tool_call_result",
                    "tool_name": "search_legal_knowledge",
                    "trace_origin": "pre_search",
                    "trace_turn": 0,
                    "found_results": found,
                    "duration_ms": tool_ms,
                    "result_preview": str(result)[:200],
                    "session_id": session_id,
                },
            )
            yield {"type": "tool_call_result", "tool": "search_legal_knowledge", "result": str(result)}
            pre_search_had_results = found
            pre_search_tool_call_id = "pre_search_1"
            pre_search_tool_call = {
                "id": pre_search_tool_call_id,
                "type": "function",
                "function": {
                    "name": "search_legal_knowledge",
                    "arguments": json.dumps(tool_args),
                },
            }
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [pre_search_tool_call],
            })
            if found:
                truncated_result = _truncate_str_to_budget(str(result))
                messages.append({
                    "role": "tool",
                    "tool_call_id": pre_search_tool_call_id,
                    "content": (
                        "Đây là kết quả DUY NHẤT từ cơ sở dữ liệu. "
                        "KHÔNG gọi search_legal_knowledge nữa — kết quả đã có ở trên.\n\n"
                        f"{truncated_result}"
                    ),
                })
            else:
                messages.append({
                    "role": "tool",
                    "tool_call_id": pre_search_tool_call_id,
                    "content": (
                        "KHÔNG tìm thấy thông tin. "
                        "CHỈ thông báo: 'Không tìm thấy thông tin trong cơ sở dữ liệu.' "
                        "KHÔNG phân tích, KHÔNG suy luận, KHÔNG gợi ý văn bản khác.\n\n"
                        f"{result}"
                    ),
                })

        for turn in range(max_turns):
            turn_count = turn + 1
            logger.info(f"Async Turn {turn_count}/{max_turns}", extra={"event": f"turn_{turn_count}", "session_id": session_id})

            # Use async_client for streaming call
            turn_start = time.perf_counter()
            # Only inject RESPONSE_PROMPT when there are actual search results
            # in context. For greetings, capability questions, or turns without
            # search results, let the LLM answer naturally.
            if not response_prompt_added and pre_search_had_results:
                messages.append({"role": "system", "content": RESPONSE_PROMPT})
                response_prompt_added = True
            request_kwargs = {
                "model": client.model,
                "messages": messages,
                "tools": tools,
                "stream": True,
                "temperature": 0.5,
            }
            request_kwargs.update(completion_options(request_kwargs["model"]))
            response = await client.async_client.chat.completions.create(**request_kwargs)

            tool_calls_accum = {}
            finish_reason = "stop"
            last_chunk = None
            _first_token = True

            async for chunk in response:
                if not chunk.choices:
                    continue
                
                delta = chunk.choices[0].delta
                
                # Track first token latency
                if _first_token and delta.content:
                    first_token_latency_ms = round((time.perf_counter() - turn_start) * 1000, 2)
                    _first_token = False
                
                # Yield content tokens immediately
                if delta.content:
                    full_text += delta.content
                    yield delta.content
                
                # Accumulate tool calls
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index
                        if idx not in tool_calls_accum:
                            tool_calls_accum[idx] = {
                                "id": None,
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                        frag = tool_calls_accum[idx]
                        if tc.id:
                            frag["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                frag["function"]["name"] = tc.function.name
                            if tc.function.arguments:
                                frag["function"]["arguments"] += tc.function.arguments
                
                # Record the first non-null finish reason for downstream logic.
                # 'stop' means normal end-of-turn; 'tool_calls' means tool
                # execution follows; 'length' means token limit hit.  All three
                # are terminal and are captured here so the check below is valid.
                fr = chunk.choices[0].finish_reason
                if fr is not None:
                    finish_reason = fr

                # Track the last chunk — it may carry usage data for cost analytics.
                last_chunk = chunk

            # Log turn decision
            logger.info(
                f"Turn {turn_count} finish: {finish_reason} | tool_calls={len(tool_calls_accum)} | pre_search_had_results={pre_search_had_results}",
                extra={
                    "event": "turn_decision",
                    "trace_turn": turn_count,
                    "finish_reason": finish_reason,
                    "num_tool_calls": len(tool_calls_accum),
                    "pre_search_had_results": pre_search_had_results,
                    "session_id": session_id,
                },
            )

            # Process tool calls if any
            if finish_reason == "tool_calls" and tool_calls_accum:
                tc_list = []
                for idx in sorted(tool_calls_accum.keys()):
                    frag = tool_calls_accum[idx]
                    tc_list.append(frag)
                
                # Add assistant message with tool calls to context
                messages.append({"role": "assistant", "content": None, "tool_calls": tc_list})
                
                # Execute tools with timing
                for frag in tc_list:
                    func_name = frag["function"]["name"]
                    try:
                        func_args = json.loads(frag["function"]["arguments"])
                    except:
                        func_args = {}

                    # Emit tool_call_start event before execution
                    yield {"type": "tool_call_start", "tool": func_name, "args": func_args}

                    # Guard: flag redundant search calls after successful pre-search
                    is_redundant = (
                        func_name == "search_legal_knowledge"
                        and pre_search_had_results
                        and turn_count >= 1
                    )
                    if is_redundant:
                        logger.warning(
                            f"Redundant LLM-initiated search_legal_knowledge ignored (turn {turn_count}, pre-search already had results). Query: {func_args.get('query', '')[:100]}",
                            extra={
                                "event": "redundant_tool_call",
                                "tool_name": func_name,
                                "trace_origin": "llm_decided",
                                "trace_turn": turn_count,
                                "pre_search_had_results": pre_search_had_results,
                                "query": func_args.get("query", ""),
                                "session_id": session_id,
                            },
                        )
                        # Skip this tool call — results already in context
                        messages.append({
                            "role": "tool",
                            "tool_call_id": frag["id"],
                            "content": "Kết quả đã được cung cấp ở trên từ pre-search. Không cần tìm kiếm lại.",
                        })
                        continue

                    logger.info(
                        f"LLM-initiated tool call: {func_name} (turn {turn_count})",
                        extra={
                            "event": "tool_call",
                            "tool_name": func_name,
                            "trace_origin": "llm_decided",
                            "trace_turn": turn_count,
                            "args": func_args,
                            "session_id": session_id,
                        },
                    )
                    tool_start = time.perf_counter()

                    async with span_context(func_name, input=func_args, as_type="tool") as tool_span:
                        result = await async_execute_tool(func_name, func_args, pre_routed=pre_routed)

                    tool_ms = round((time.perf_counter() - tool_start) * 1000, 2)
                    tool_timings[func_name] = tool_ms
                    tool_span.update(output={"result_preview": str(result)[:200]}, metadata={"duration_ms": tool_ms})

                    found = "không tìm thấy" not in str(result).lower() and "no relevant" not in str(result).lower()
                    logger.info(
                        f"LLM-initiated tool result: {func_name} (turn {turn_count})",
                        extra={
                            "event": "tool_call_result",
                            "tool_name": func_name,
                            "trace_origin": "llm_decided",
                            "trace_turn": turn_count,
                            "found_results": found,
                            "duration_ms": tool_ms,
                            "session_id": session_id,
                        },
                    )

                    # Emit tool_call_result event after execution
                    yield {"type": "tool_call_result", "tool": func_name, "result": str(result)}

                    if func_name == "search_legal_knowledge":
                        last_search_query = _sanitize_search_query(func_args.get("query", ""))

                    messages.append({
                        "role": "tool",
                        "tool_call_id": frag["id"],
                        "content": str(result),
                    })

                # After all tool results, inject response formatting instructions
                if not response_prompt_added:
                    messages.append({"role": "system", "content": RESPONSE_PROMPT})
                    response_prompt_added = True

                # Continue to next turn
                continue
            else:
                # No tool calls — turn is done; extract usage from last_chunk.
                turn_elapsed_ms = round((time.perf_counter() - turn_start) * 1000, 2)
                llm_timings.append(turn_elapsed_ms)
                # DashScope streaming responses include a final chunk with usage data
                # when stream_options={'include_usage': True} is set. If usage is absent
                # (e.g. provider doesn't support it), fall back to tiktoken estimation.
                if last_chunk and hasattr(last_chunk, "usage") and last_chunk.usage is not None:
                    u = last_chunk.usage
                    token_metrics = {
                        "prompt_tokens": getattr(u, "prompt_tokens", None) or 0,
                        "completion_tokens": getattr(u, "completion_tokens", None) or 0,
                        "total_tokens": getattr(u, "total_tokens", None) or 0,
                    }
                elif messages:
                    token_metrics = _count_tokens_via_tiktoken(messages)

                logger.info(
                    "Streaming complete",
                    extra={
                        "event": "streaming_complete",
                        "session_id": session_id,
                        "turn_count": turn_count,
                        "token_count": token_metrics.get("total_tokens", 0) if token_metrics else 0,
                    },
                )
                break

        # Attach token/cost metadata to the current Langfuse span.
        # Guarded by try/except so tracing failures never break streaming.
        try:
            if is_tracing_enabled() and token_metrics is not None:
                span = get_current_span()
                if span is not None:
                    span.update(metadata={
                        "total_tokens": token_metrics.get("total_tokens", 0),
                        "prompt_tokens": token_metrics.get("prompt_tokens", 0),
                        "completion_tokens": token_metrics.get("completion_tokens", 0),
                        "llm_turn_count": turn_count,
                        "llm_turn_timings_ms": llm_timings,
                        "llm_first_token_latency_ms": first_token_latency_ms,
                        "llm_total_time_ms": round((time.perf_counter() - _stream_start) * 1000, 2),
                    })
                    if hasattr(last_chunk, "usage") and last_chunk.usage is not None:
                        u = last_chunk.usage
                        span.update(usage={
                            "prompt_tokens": getattr(u, "prompt_tokens", 0),
                            "completion_tokens": getattr(u, "completion_tokens", 0),
                            "total_tokens": getattr(u, "total_tokens", 0),
                        })
            # Also inject tool timings even if token_metrics is None
            if is_tracing_enabled() and tool_timings:
                span = get_current_span()
                if span is not None:
                    span.update(metadata={"tool_timings_ms": tool_timings})
        except Exception:
            pass  # Never break streaming if Langfuse metadata attachment fails

        # Persist assistant response (normalized)
        if session_id and db is not None and full_text:
            try:
                add_message(db, session_id, "assistant", normalize_citation(full_text), token_metrics=token_metrics)
            except Exception as e:
                logger.warning(f"Failed to persist assistant message: {e}")

    except Exception as e:
        logger.error(f"Async streaming error: {e}", extra={"event": "streaming_error"})
        # Langfuse error annotation — wrapped in try/except so tracing never breaks streaming
        try:
            if is_tracing_enabled():
                span = get_current_span()
                if span is not None:
                    span.update(metadata={
                        "error_type": type(e).__name__,
                        "error_message": str(e),
                    })
        except Exception:
            pass  # Never break streaming if Langfuse annotation fails
        raise

    yield None
