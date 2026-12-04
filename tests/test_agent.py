"""The Pydantic AI agent and the streaming chat turn, on local fake models."""
import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from src.agent.agent import MAX_TURNS_MESSAGE, PRE_SEARCH_CALL_ID, LegalAgent
from src.agent.streaming import agent_stream_generator
from src.db.models import ChatMessage, ChatSession
from src.services.semantic_router import Intent
from src.agent.sessions import add_message

RESULT = "SOURCE: Luật Giáo dục, Điều 5\nCONTENT: Quy định mẫu"


@pytest.fixture
def search(monkeypatch):
    mock = AsyncMock(return_value=RESULT)
    monkeypatch.setattr("src.agent.agent.async_execute_tool", mock)
    monkeypatch.setattr("src.agent.streaming.async_execute_tool", mock)
    return mock


@pytest.fixture
def chat_session(db_session, admin_user):
    session = ChatSession(user_id=admin_user["id"], title="t")
    db_session.add(session)
    db_session.commit()
    return session.id


def _agent(seen: list, tool_calls: int = 0) -> LegalAgent:
    """Fake model: requests ``tool_calls`` parallel searches first, then answers."""
    async def stream(messages, info):
        seen.append((messages, [t.name for t in info.function_tools]))
        returned = any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if tool_calls and not returned:
            yield {
                i: DeltaToolCall(name="search_legal_knowledge", json_args=f'{{"query": "q{i}"}}', tool_call_id=f"c{i}")
                for i in range(tool_calls)
            }
        else:
            yield "Theo luật giáo dục "
            yield "điều 5 khoản 1."

    return LegalAgent(model=FunctionModel(stream_function=stream))


def _run(agent, question, **kwargs):
    async def collect():
        return [item async for item in agent_stream_generator(agent, question, **kwargs)]

    return asyncio.run(collect())


def test_model_tool_calls_emit_paired_events(search):
    items = _run(_agent([], tool_calls=2), "hỏi")

    events = [i["type"] for i in items if isinstance(i, dict)]
    assert events == ["tool_call_start", "tool_call_result"] * 2
    assert search.await_count == 2
    assert "".join(i for i in items if isinstance(i, str)) == "Theo luật giáo dục điều 5 khoản 1."
    assert items[-1] is None


def test_presearch_is_injected_as_tool_result(search):
    seen = []
    items = _run(_agent(seen), "học phí đại học", pre_routed={"intent": Intent.LEGAL_EDU, "confidence": 0.9})

    assert [i["type"] for i in items if isinstance(i, dict)] == ["tool_call_start", "tool_call_result"]
    returns = [p for m in seen[0][0] for p in m.parts if isinstance(p, ToolReturnPart)]
    assert returns[0].tool_call_id == PRE_SEARCH_CALL_ID
    assert "Quy định mẫu" in returns[0].content


def test_without_tools_the_model_is_offered_none(search):
    seen = []
    _run(_agent(seen), "xin chào", use_tools=False)

    assert seen[0][1] == []
    search.assert_not_awaited()


def test_followup_is_enriched_although_question_already_persisted(search, db_session, chat_session):
    add_message(db_session, chat_session, "user", "Quy định học phí đại học là gì?")
    add_message(db_session, chat_session, "assistant", "Trả lời.")
    # The web app stores the new question before it opens the stream.
    add_message(db_session, chat_session, "user", "còn nghị định thì sao?")

    seen = []
    _run(_agent(seen), "còn nghị định thì sao?", session_id=chat_session, db=db_session, use_tools=False)

    query = search.await_args.args[1]["query"]
    assert "học phí đại học" in query
    prompts = [p.content for m in seen[0][0] if isinstance(m, ModelRequest) for p in m.parts if isinstance(p, UserPromptPart)]
    assert prompts.count("còn nghị định thì sao?") == 1

    stored = db_session.query(ChatMessage).filter(ChatMessage.session_id == chat_session).all()
    assert len([m for m in stored if m.role == "user"]) == 2
    answer = next(m for m in stored if m.role == "assistant" and m.content != "Trả lời.")
    assert "Điều 5, Khoản 1" in answer.content
    assert answer.total_tokens > 0


def test_turn_limit_is_reported_when_streaming(search):
    items = _run(_agent([], tool_calls=1), "hỏi", max_turns=1)

    assert any(isinstance(i, str) and i for i in items)
    assert items[-1] is None


def test_blocking_run_and_turn_limit(search):
    async def always_search(messages, info):
        from pydantic_ai.messages import ModelResponse, ToolCallPart
        return ModelResponse(parts=[ToolCallPart("search_legal_knowledge", {"query": "q"})])

    agent = LegalAgent(model=FunctionModel(always_search))

    assert agent.run("hỏi", max_turns=2) == MAX_TURNS_MESSAGE
