"""Chat endpoints: SSE streaming and synchronous response.

POST /api/chat/stream — Server-Sent Events with token-by-token delivery.
POST /api/chat      — Synchronous JSON response collecting all tokens.

Both endpoints require JWT authentication, integrate with the session layer,
and handle multi-turn tool calling via the streaming agent generator.

Observability:
- event='chat_stream_request' / event='chat_sync_request' — request start
- event='chat_stream_complete' / event='chat_sync_complete' — request end
- event='chat_stream_error' / event='chat_sync_error' — errors (no message content logged)
"""

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.agent.sessions import add_message
from src.core.auth import get_current_active_user
from src.core.guardrails import normalize_citation
from src.core.langfuse_tracing import RequestTrace, span_context, trace_attributes
from src.db.database import get_db
from src.db.models import User
from src.services.self_check import schedule_faithfulness_check

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


# --- Schemas ---

class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    session_id: Optional[str] = None


# --- SSE formatting helper ---

def _sse_event(data: dict, event: Optional[str] = None) -> str:
    """Format a dict as an SSE event string.

    Uses the standard SSE wire format:
      [event: <event>\n]data: <json>\n\n
    """
    lines = []
    if event is not None:
        lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data)}")
    lines.append("")  # trailing newline
    lines.append("")  # blank line terminates event
    return "\n".join(lines)


def _handle_route_sync(query: str, has_context: bool) -> tuple[str, str, float]:
    """Run sync routing/FAQ lookup outside the event loop."""
    from src.services.route_handler import get_route_handler

    route_handler = get_route_handler()
    return route_handler.handle(query, has_context=has_context)


async def _handle_route(query: str, has_context: bool) -> tuple[str, str, float]:
    return await asyncio.to_thread(_handle_route_sync, query, has_context)


async def _traced_route(
    query: str, has_context: bool, user_id: str, session_id: Optional[str], trace: RequestTrace,
) -> tuple[str, str, float]:
    """Routing, recorded as the first step of the request's trace."""
    with trace_attributes(user_id=user_id, session_id=session_id, trace_name="chat"):
        async with span_context("guardrail_and_routing", input=query, trace_context=trace.context) as span:
            response, intent, confidence = await _handle_route(query, has_context=has_context)
            span.update(output={"intent": intent, "confidence": confidence,
                                "answered_by_router": bool(response)})
    return response, intent, confidence


def _agent_routing(intent: str, confidence: float) -> dict:
    """Translate a router label into agent_stream_generator arguments."""
    from src.services.semantic_router import Intent as IntentEnum

    raw = intent.split(":")[-1].lower()
    if raw not in IntentEnum._value2member_map_:
        return {"pre_routed": None, "use_tools": True}
    intent_enum = IntentEnum(raw)
    no_search = (IntentEnum.CHITCHAT, IntentEnum.CLARIFY, IntentEnum.NON_LEGAL, IntentEnum.OUT_OF_SCOPE)
    return {
        "pre_routed": {"intent": intent_enum, "confidence": confidence, "ambiguity": 0.3},
        "use_tools": intent_enum not in no_search,
    }


async def _yield_direct_response(
    response: str,
    intent: str,
    session_id: Optional[str],
    db: Session,
    trace_id: Optional[str] = None,
):
    """Emit a complete SSE response for router short-circuit paths."""
    yield _sse_event({"token": response, "intent": intent, "session_id": session_id}, event="token")
    if session_id is not None:
        try:
            add_message(db, session_id, "assistant", response)
        except Exception as e:
            logger.warning("Failed to persist direct assistant message: %s", e)
    yield _sse_event({
        "done": True,
        "response": normalize_citation(response),
        "session_id": session_id,
        "trace_id": trace_id,
    }, event="done")


# --- SSE streaming endpoint ---

async def _heartbeat_generator():
    """Background task that emits a ping every 10 seconds.
    
    Runs independently of the token stream so pings fire even during
    long LLM processing pauses (no tokens yielded). Uses 10s interval
    (less than the 15s proxy timeout) to ensure at least one ping
    arrives before any timeout window closes.
    """
    while True:
        await asyncio.sleep(10)
        yield _sse_event({"type": "ping"}, event="ping")


async def _stream_event_generator(
    query: str,
    session_id: Optional[str],
    user_id: str,
    db: Session,
) -> str:
    """Stream one chat request as SSE events, traced as a single Langfuse trace."""
    trace = RequestTrace("chat", input=query, user_id=user_id, session_id=session_id)
    try:
        async for event in _chat_events(query, session_id, user_id, db, trace):
            yield event
    finally:
        trace.end()


async def _chat_events(
    query: str,
    session_id: Optional[str],
    user_id: str,
    db: Session,
    trace: RequestTrace,
) -> str:
    """Async generator that yields SSE-formatted strings for each token.

    Emits heartbeat ping events every 10 seconds via a dedicated background
    task to prevent proxy/load-balancer timeouts on long-running streams,
    regardless of whether tokens are currently being received.
    """
    has_context = session_id is not None

    # Input guard: block prompt injection before routing
    from src.core.guardrails import check_prompt_injection, get_injection_warning

    if check_prompt_injection(query):
        warning = get_injection_warning(query)
        trace.output = warning
        yield _sse_event({"token": warning, "intent": "injection_blocked"}, event="token")
        yield _sse_event({
            "done": True,
            "response": warning,
            "session_id": session_id,
            "trace_id": trace.trace_id,
        }, event="done")
        return

    # Send a first byte before sync model/router initialization starts. This
    # keeps proxies and the browser from treating cold-start routing as silence.
    yield _sse_event({"type": "ping", "stage": "routing"}, event="ping")

    response, intent, confidence = await _traced_route(query, has_context, user_id, session_id, trace)

    if response:
        trace.output = response
        async for event in _yield_direct_response(response, intent, session_id, db, trace.trace_id):
            yield event
        return

    # Signal transition to full LLM+tools agent (after routing). Helps the client
    # show agentic progress instead of a generic "typing" state during cold start.
    yield _sse_event({"type": "ping", "stage": "agent"}, event="ping")

    from src.agent.agent import create_agent
    from src.agent.streaming import agent_stream_generator

    routing = _agent_routing(intent, confidence)
    run_info: dict = {}
    try:
        agent = create_agent()
    except Exception as e:
        logger.error(
            "Agent initialization failed",
            extra={"event": "chat_stream_error", "session_id": session_id, "error_type": type(e).__name__},
        )
        yield _sse_event({"error": "Streaming failed", "session_id": session_id}, event="error")
        return
    full_text = ""
    contexts: list[str] = []

    async def _token_generator():
        """Wrap agent_stream_generator so we can interleave with heartbeat."""
        async for token in agent_stream_generator(
            agent=agent,
            user_input=query,
            session_id=session_id,
            db=db,
            user_id=user_id,
            run_info=run_info,
            **routing,
            trace_context=trace.context,
        ):
            yield token

    # Run token generator and heartbeat in parallel
    token_iter = _token_generator()
    heartbeat_iter = _heartbeat_generator()

    token_task: Optional[asyncio.Task] = None
    heartbeat_task: Optional[asyncio.Task] = None

    async def _cancel_all():
        """Cancel and await both tasks, suppressing CancelledError."""
        for t in (token_task, heartbeat_task):
            if t is not None:
                t.cancel()
                try:
                    await t
                except (asyncio.CancelledError, Exception):
                    pass

    try:
        # Use asyncio.gather to interleave both async generators.
        # When token yields None, the stream is complete.
        token_task = asyncio.create_task(_aget_from_iter(token_iter))
        heartbeat_task = asyncio.create_task(_aget_from_iter(heartbeat_iter))

        # Use asyncio.wait with FIRST_COMPLETED and drain both tasks if they
        # complete simultaneously (avoids losing one event when both fire at once).
        while True:
            done, _ = await asyncio.wait(
                [token_task, heartbeat_task],
                return_when=asyncio.FIRST_COMPLETED,
            )

            # Drain any other task that also completed — process both since
            # asyncio.wait only wakes on the first-completed.
            if token_task in done and heartbeat_task in done:
                # Both completed at the same time — drain token first (it may
                # signal end-of-stream), then handle heartbeat.
                token_result = token_task.result()
                token_task.cancel()
                heartbeat_result = heartbeat_task.result()
                heartbeat_task.cancel()

                # Stream termination check must come before heartbeat restart
                if token_result is None:
                    normalized_text = normalize_citation(full_text)
                    trace.output = normalized_text
                    schedule_faithfulness_check(query, contexts, normalized_text, trace, user_id, session_id)
                    yield _sse_event({
                        "done": True,
                        "response": normalized_text,
                        "session_id": session_id,
                        "trace_id": run_info.get("trace_id"),
                    }, event="done")
                    await _cancel_all()
                    return

                _collect_context(token_result, contexts)
                if isinstance(token_result, dict):
                    yield _sse_event(token_result, event="tool_call")
                else:
                    full_text += token_result
                    yield _sse_event({"token": token_result, "session_id": session_id}, event="token")

                # Yield pending heartbeat before restarting token
                yield heartbeat_result
                token_task = asyncio.create_task(_aget_from_iter(token_iter))
                heartbeat_task = asyncio.create_task(_aget_from_iter(heartbeat_iter))
                continue

            if token_task in done:
                result = token_task.result()
                token_task.cancel()
                if result is None:
                    normalized_text = normalize_citation(full_text)
                    trace.output = normalized_text
                    schedule_faithfulness_check(query, contexts, normalized_text, trace, user_id, session_id)
                    yield _sse_event({
                        "done": True,
                        "response": normalized_text,
                        "session_id": session_id,
                        "trace_id": run_info.get("trace_id"),
                    }, event="done")
                    await _cancel_all()
                    return

                _collect_context(result, contexts)
                if isinstance(result, dict):
                    yield _sse_event(result, event="tool_call")
                else:
                    full_text += result
                    yield _sse_event({"token": result, "session_id": session_id}, event="token")

                token_task = asyncio.create_task(_aget_from_iter(token_iter))

            if heartbeat_task in done:
                result = heartbeat_task.result()
                heartbeat_task.cancel()
                yield result
                heartbeat_task = asyncio.create_task(_aget_from_iter(heartbeat_iter))

    except asyncio.CancelledError:
        # Client disconnected — clean up and exit gracefully
        await _cancel_all()
        return
    except Exception as e:
        logger.error(
            "Streaming failed",
            extra={
                "event": "chat_stream_error",
                "user_id": user_id,
                "session_id": session_id,
                "error_type": type(e).__name__,
            },
        )
        yield _sse_event({
            "error": "Streaming failed",
            "session_id": session_id,
        }, event="error")
        await _cancel_all()


def _collect_context(item, contexts: list[str]) -> None:
    """Keep the text of each tool result: it is what the answer must be grounded in."""
    if isinstance(item, dict) and item.get("type") == "tool_call_result":
        contexts.append(str(item["result"]))


async def _aget_from_iter(iter):
    """Get the next item from an async generator, or None on StopIteration."""
    try:
        return await iter.__anext__()
    except StopAsyncIteration:
        return None


@router.post("/stream")
async def chat_stream(
    body: ChatRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream chat response as Server-Sent Events with token-by-token delivery."""
    logger.info(
        "Chat stream request",
        extra={
            "event": "chat_stream_request",
            "user_id": current_user.id,
            "session_id": body.session_id,
        },
    )

    return StreamingResponse(
        _stream_event_generator(
            query=body.query,
            session_id=body.session_id,
            user_id=current_user.id,
            db=db,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# --- Synchronous endpoint ---

@router.post("")
async def chat_sync(
    body: ChatRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Return a synchronous chat response by collecting all tokens from the generator."""
    logger.info(
        "Chat sync request",
        extra={
            "event": "chat_sync_request",
            "user_id": current_user.id,
            "session_id": body.session_id,
        },
    )

    has_context = body.session_id is not None

    # Input guard: block prompt injection before routing
    from src.core.guardrails import check_prompt_injection, get_injection_warning

    if check_prompt_injection(body.query):
        return ChatResponse(
            response=get_injection_warning(body.query),
            session_id=body.session_id,
        )

    trace = RequestTrace("chat", input=body.query, user_id=current_user.id, session_id=body.session_id)
    try:
        response = await _answer_sync(body, current_user, db, has_context, trace)
        trace.output = response
    finally:
        trace.end()
    return ChatResponse(response=response, session_id=body.session_id)


async def _answer_sync(
    body: ChatRequest, current_user: User, db: Session, has_context: bool, trace: RequestTrace,
) -> str:
    response, intent, confidence = await _traced_route(
        body.query, has_context, current_user.id, body.session_id, trace)
    if response:
        return response

    from src.agent.agent import create_agent
    from src.agent.streaming import agent_stream_generator

    tokens: list[str] = []
    contexts: list[str] = []

    try:
        async for token in agent_stream_generator(
            agent=create_agent(),
            user_input=body.query,
            session_id=body.session_id,
            db=db,
            user_id=current_user.id,
            **_agent_routing(intent, confidence),
            trace_context=trace.context,
        ):
            if token is None:
                break
            _collect_context(token, contexts)
            if isinstance(token, str):
                tokens.append(token)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Chat sync failed",
            extra={
                "event": "chat_sync_error",
                "user_id": current_user.id,
                "session_id": body.session_id,
                "error_type": type(e).__name__,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Chat processing failed",
        ) from e

    full_response = "".join(tokens)

    # Output guard: normalize citation format before returning
    full_response = normalize_citation(full_response)

    logger.info(
        "Chat sync complete",
        extra={
            "event": "chat_sync_complete",
            "user_id": current_user.id,
            "session_id": body.session_id,
            "token_count": len(tokens),
        },
    )

    schedule_faithfulness_check(
        body.query, contexts, full_response, trace, current_user.id, body.session_id)
    return full_response
