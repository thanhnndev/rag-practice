"""Comprehensive test suite for chat endpoints (SSE streaming and sync).

Covers: auth enforcement, SSE event format, sync response shape, session
integration, empty query validation, agent error handling, and heartbeat.
All tests use mocked OpenAI client — no live API calls.

Uses the ``mock_agent`` fixture from conftest.py which injects a mock
``src.agent`` module into sys.modules via patch.dict('sys.modules', ...),
following the Python docs best practice for mocking locally-imported
modules inside function bodies.
"""
import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.auth import create_access_token
from src.db.database import Base, get_db
from src.main import app

# Save the original limiter before any test modifies it
_ORIGINAL_LIMITER = app.state.limiter

# ---------------------------------------------------------------------------
# Test DB configuration — uses a separate file from other test files
# ---------------------------------------------------------------------------

TEST_DB_PATH = Path(__file__).parent / "test_chat.db"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ---------------------------------------------------------------------------
# Database fixtures (local to this file — fresh DB per test)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="function")
def db_engine():
    """Create a fresh SQLite engine per test with full schema."""
    engine = create_engine(
        "sqlite:///./tests/test_chat.db",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink(missing_ok=True)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Yield a Session bound to the test engine."""
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_engine
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_engine):
    """TestClient with get_db overridden to the test engine."""
    def override_get_db():
        TestingSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=db_engine
        )
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    app.state.limiter = _ORIGINAL_LIMITER


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_user(db_session, email, password, role="user", is_active=True):
    """Create a User directly in the test DB and return the ORM object."""
    from src.db.models import User
    user = User(
        email=email,
        hashed_password=pwd_context.hash(password),
        role=role,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _make_auth_headers(db_session, email, password):
    """Create a user in DB and return Bearer auth headers.

    Generates JWT tokens directly via create_access_token() to avoid the
    rate-limited login endpoint (MEM024).
    """
    user = _create_user(db_session, email, password)
    token = create_access_token(data={"sub": user.email})
    return user, token, {"Authorization": f"Bearer {token}"}


def _make_stream_chunks(tokens, finish_reason="stop"):
    """Return a list of mock ChatCompletionChunk objects.

    Each token chunk has content=token with finish_reason=None.
    The final chunk has finish_reason=finish_reason.
    """
    chunks = []
    for i, token in enumerate(tokens):
        chunk = MagicMock()
        chunk.id = "test-chunk"
        delta = MagicMock()
        delta.content = token
        delta.tool_calls = None
        choice = MagicMock()
        choice.delta = delta
        choice.finish_reason = None
        choice.index = 0
        chunk.choices = [choice]
        chunks.append(chunk)

    # Final chunk with finish_reason
    final = MagicMock()
    final.id = "test-chunk"
    delta = MagicMock()
    delta.content = None
    delta.tool_calls = None
    choice = MagicMock()
    choice.delta = delta
    choice.finish_reason = finish_reason
    choice.index = 0
    final.choices = [choice]
    chunks.append(final)

    return chunks


def _make_tool_call_stream_chunks(tool_name="search_legal_knowledge", tool_args='{"query": "test"}', tool_result="Found relevant law.", final_response="Based on the law..."):
    """Return mock chunks simulating a tool call turn followed by a final response.

    Turn 1: tool_call finish_reason
    Turn 2: final response with content
    """
    chunks = []

    # Turn 1: tool call
    tc_chunk = MagicMock()
    tc_chunk.id = "test-chunk"
    delta = MagicMock()
    delta.content = None
    tc_func = MagicMock()
    tc_func.name = tool_name
    tc_func.arguments = tool_args
    tc_item = MagicMock()
    tc_item.index = 0
    tc_item.id = f"call_0"
    tc_item.function = tc_func
    delta.tool_calls = [tc_item]
    choice = MagicMock()
    choice.delta = delta
    choice.finish_reason = "tool_calls"
    choice.index = 0
    tc_chunk.choices = [choice]
    chunks.append(tc_chunk)

    # Turn 2: final response
    for token in final_response.split():
        fr_chunk = MagicMock()
        fr_chunk.id = "test-chunk"
        delta = MagicMock()
        delta.content = token + " "
        delta.tool_calls = None
        choice = MagicMock()
        choice.delta = delta
        choice.finish_reason = None
        choice.index = 0
        fr_chunk.choices = [choice]
        chunks.append(fr_chunk)

    # Final chunk
    final = MagicMock()
    final.id = "test-chunk"
    delta = MagicMock()
    delta.content = None
    delta.tool_calls = None
    choice = MagicMock()
    choice.delta = delta
    choice.finish_reason = "stop"
    choice.index = 0
    final.choices = [choice]
    chunks.append(final)

    return chunks


def _make_mock_client(chunks):
    """Create a mock OpenAI client whose chat.completions.create returns an async iterator of the given chunks.

    streaming.py always awaits async_client.chat.completions.create(...), so the
    return value must be awaitable (AsyncMock wrapping an async iterator) — not a
    plain sync iter() which raises "'MagicMock' object can't be awaited".
    """

    class _AsyncChunkIterator:
        """Async iterator wrapping a sync iterator of chunks."""

        def __init__(self, chunk_list):
            self._chunks = iter(chunk_list)

        def __aiter__(self):
            return self

        async def __anext__(self):
            try:
                return next(self._chunks)
            except StopIteration:
                raise StopAsyncIteration

    mock_client = MagicMock()
    mock_client.async_client = MagicMock()
    mock_client.async_client.chat.completions.create = AsyncMock(
        return_value=_AsyncChunkIterator(chunks)
    )
    return mock_client


class _SlowAsyncIterator:
    """Wraps an iterator of chunks with asyncio.sleep between each yield.

    Simulates slow token delivery so a stream can exceed the 15-second heartbeat
    interval — used to verify heartbeat pings appear during long-running streams.
    """

    def __init__(self, chunks, delay_per_chunk_ms: int = 100):
        self._chunks = iter(chunks)
        self._delay = delay_per_chunk_ms / 1000.0

    def __aiter__(self):
        return self

    async def __anext__(self):
        await asyncio.sleep(self._delay)
        return next(self._chunks)


async def _slow_async_generator(chunks, delay_per_chunk_ms: int = 100):
    """Async generator that yields chunks with a delay between each.

    Simulates slow token delivery for heartbeat timing tests.
    """
    for chunk in chunks:
        await asyncio.sleep(delay_per_chunk_ms / 1000.0)
        yield chunk


def _make_slow_mock_client(chunks, delay_per_chunk_ms: int = 100):
    """Create a mock client whose async_client returns a slow async iterator.

    Pass delay_per_chunk_ms to control how slowly tokens are delivered.
    A stream of 200 tokens at 100ms each = ~20 seconds, which exceeds the
    15-second heartbeat interval so ping events should appear mid-stream.

    The mock client must provide an ``async_client`` attribute whose
    ``chat.completions.create`` is an AsyncMock that yields the async generator.
    Using AsyncMock (not MagicMock) for create() is essential: the streaming
    code does ``await client.async_client.chat.completions.create(...)``, and
    AsyncMock's await returns return_value, whereas MagicMock would try to
    await the return_value itself.
    """
    mock_client = MagicMock()
    mock_client.async_client = MagicMock()
    mock_client.async_client.chat.completions.create = AsyncMock(
        return_value=_slow_async_generator(chunks, delay_per_chunk_ms=delay_per_chunk_ms)
    )
    return mock_client


def _make_tool_call_stream_chunks_with_result(
    tool_name="search_legal_knowledge",
    tool_args='{"query": "test"}',
    tool_result="Found relevant law.",
    final_response="Based on the law...",
):
    """Return mock chunks simulating a tool call turn followed by a final response.

    Mirrors _make_tool_call_stream_chunks but also returns the expected tool
    result string — needed for SSE event assertions.
    """
    chunks = []

    # Turn 1: tool call
    tc_chunk = MagicMock()
    tc_chunk.id = "test-chunk"
    delta = MagicMock()
    delta.content = None
    tc_func = MagicMock()
    tc_func.name = tool_name
    tc_func.arguments = tool_args
    tc_item = MagicMock()
    tc_item.index = 0
    tc_item.id = "call_0"
    tc_item.type = "function"
    tc_item.function = tc_func
    delta.tool_calls = [tc_item]
    choice = MagicMock()
    choice.delta = delta
    choice.finish_reason = "tool_calls"
    choice.index = 0
    tc_chunk.choices = [choice]
    chunks.append(tc_chunk)

    # Tool result message (sent as a separate turn after tool execution)
    # The streaming generator receives this via the next LLM turn
    for token in final_response.split():
        fr_chunk = MagicMock()
        fr_chunk.id = "test-chunk"
        delta = MagicMock()
        delta.content = token + " "
        delta.tool_calls = None
        choice = MagicMock()
        choice.delta = delta
        choice.finish_reason = None
        choice.index = 0
        fr_chunk.choices = [choice]
        chunks.append(fr_chunk)

    # Final chunk
    final = MagicMock()
    final.id = "test-chunk"
    delta = MagicMock()
    delta.content = None
    delta.tool_calls = None
    choice = MagicMock()
    choice.delta = delta
    choice.finish_reason = "stop"
    choice.index = 0
    final.choices = [choice]
    chunks.append(final)

    return chunks, tool_result


# ---------------------------------------------------------------------------
# Auth enforcement tests
# ---------------------------------------------------------------------------

def test_chat_stream_requires_auth(client, db_session):
    """POST /api/chat/stream without token → 401."""
    resp = client.post(
        "/api/chat/stream",
        json={"query": "test"},
    )
    assert resp.status_code == 401


def test_chat_sync_requires_auth(client, db_session):
    """POST /api/chat without token → 401."""
    resp = client.post(
        "/api/chat",
        json={"query": "test"},
    )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Sync response tests
# ---------------------------------------------------------------------------

def test_chat_sync_returns_response(client, db_session, mock_agent):
    """POST /api/chat with valid JWT, mock client returns tokens → 200 with concatenated response."""
    _, _, headers = _make_auth_headers(db_session, "sync_user@example.com", "password123")
    tokens = ["Hello", " ", "world", "!"]
    mock_client = _make_mock_client(_make_stream_chunks(tokens))

    mock_agent.create_agent.return_value = mock_client
    resp = client.post(
        "/api/chat",
        json={"query": "Test query"},
        headers=headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert "response" in data
    assert data["response"] == "".join(tokens)


# ---------------------------------------------------------------------------
# SSE event format tests
# ---------------------------------------------------------------------------

def test_chat_stream_sse_format(client, db_session, mock_agent):
    """POST /api/chat/stream with valid JWT → SSE events with token and done format."""
    _, _, headers = _make_auth_headers(db_session, "sse_user@example.com", "password123")
    tokens = ["Hello", " ", "world"]
    mock_client = _make_mock_client(_make_stream_chunks(tokens))

    mock_agent.create_agent.return_value = mock_client
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"query": "Test query"},
        headers=headers,
    ) as resp:
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/event-stream" in content_type

        lines = list(resp.iter_lines())
        token_events = []
        done_event = None

        for line in lines:
            if line.startswith("data:"):
                import json
                data = json.loads(line[len("data:"):].strip())
                if "token" in data:
                    token_events.append(data["token"])
                if data.get("done") is True:
                    done_event = data

        # Verify token events
        assert token_events == tokens
        # Verify final done event
        assert done_event is not None
        assert "response" in done_event
        assert done_event["response"] == "".join(tokens)


def test_chat_stream_short_circuit_emits_done(db_session, monkeypatch):
    """Router short-circuit responses must still terminate the SSE stream."""
    from src.api import chat_router

    class DirectHandler:
        def handle(self, query, has_context=False):
            return "Xin chào! Bạn cần hỏi gì về pháp luật giáo dục?", "FAQ", 0.9

    monkeypatch.setattr(
        "src.services.route_handler.get_route_handler",
        lambda: DirectHandler(),
    )
    monkeypatch.setattr(chat_router, "add_message", lambda *args, **kwargs: None)

    async def collect_chunks():
        return [
            chunk
            async for chunk in chat_router._stream_event_generator(
                query="Xin chào bạn",
                session_id="session-1",
                user_id="user-1",
                db=db_session,
            )
        ]

    chunks = asyncio.run(collect_chunks())

    body = "".join(chunks)
    assert "event: token" in body
    assert "event: done" in body
    assert '"done": true' in body


# ---------------------------------------------------------------------------
# Session integration tests
# ---------------------------------------------------------------------------

def test_chat_sync_with_session_persists_messages(client, db_session, mock_agent):
    """POST /api/chat with session_id → user and assistant messages persisted in DB."""
    from src.db.models import ChatMessage

    # Create user and session
    user, _, headers = _make_auth_headers(db_session, "session_user@example.com", "password123")
    tokens = ["Session", " ", "response"]
    mock_client = _make_mock_client(_make_stream_chunks(tokens))

    # Create session via sessions endpoint
    session_resp = client.post(
        "/api/sessions/",
        json={"title": "Test Session"},
        headers=headers,
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    # POST chat with session_id
    mock_agent.create_agent.return_value = mock_client
    resp = client.post(
        "/api/chat",
        json={"query": "Test query", "session_id": session_id},
        headers=headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["response"] == "".join(tokens)
    assert data["session_id"] == session_id

    # Verify user message persisted
    user_msgs = (
        db_session.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id, ChatMessage.role == "user")
        .all()
    )
    assert len(user_msgs) == 1
    assert user_msgs[0].content == "Test query"

    # Verify assistant message persisted
    assistant_msgs = (
        db_session.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id, ChatMessage.role == "assistant")
        .all()
    )
    assert len(assistant_msgs) == 1
    assert assistant_msgs[0].content == "".join(tokens)


def test_chat_sync_without_session(client, db_session, mock_agent):
    """POST /api/chat without session_id → response returned, no messages in DB."""
    from src.db.models import ChatMessage

    _, _, headers = _make_auth_headers(db_session, "no_session@example.com", "password123")
    tokens = ["No", " ", "session"]
    mock_client = _make_mock_client(_make_stream_chunks(tokens))

    mock_agent.create_agent.return_value = mock_client
    resp = client.post(
        "/api/chat",
        json={"query": "Test query"},
        headers=headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["response"] == "".join(tokens)
    assert data["session_id"] is None

    # No messages should be in DB (no session_id)
    msg_count = db_session.query(ChatMessage).count()
    assert msg_count == 0


# ---------------------------------------------------------------------------
# Empty query validation tests
# ---------------------------------------------------------------------------

def test_chat_sync_empty_query(client, db_session):
    """POST /api/chat with empty query → 422 validation error."""
    _, _, headers = _make_auth_headers(db_session, "empty_user@example.com", "password123")

    resp = client.post(
        "/api/chat",
        json={"query": ""},
        headers=headers,
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------

def test_chat_sync_agent_error(client, db_session, mock_agent):
    """Mock client raises Exception → 500 response with error detail."""
    _, _, headers = _make_auth_headers(db_session, "error_user@example.com", "password123")

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = Exception("API connection failed")

    mock_agent.create_agent.return_value = mock_client
    resp = client.post(
        "/api/chat",
        json={"query": "This will fail"},
        headers=headers,
    )

    assert resp.status_code == 500
    data = resp.json()
    assert "detail" in data
    assert "failed" in data["detail"].lower()


# ---------------------------------------------------------------------------
# Heartbeat / SSE generator tests
# ---------------------------------------------------------------------------

def test_chat_stream_heartbeat_generator(client, db_session):
    """Verify that the SSE event generator yields proper SSE-formatted events.

    Since TestClient may not support real-time streaming timing, we verify
    that _sse_event produces correctly formatted SSE strings with data: prefix.
    """
    from src.api.chat_router import _sse_event

    # Test token event format
    token_event = _sse_event({"token": "Hello", "session_id": "test-123"}, event="token")
    assert "data:" in token_event
    parsed = json.loads(token_event.split("data:")[1].strip())
    assert parsed["token"] == "Hello"
    assert parsed["session_id"] == "test-123"

    # Test done event format
    done_event = _sse_event({
        "done": True,
        "response": "Full response",
        "session_id": "test-123",
    }, event="done")
    assert "data:" in done_event
    parsed_done = json.loads(done_event.split("data:")[1].strip())
    assert parsed_done["done"] is True
    assert parsed_done["response"] == "Full response"

    # Test error event format
    error_event = _sse_event({
        "error": "Something went wrong",
        "session_id": "test-123",
    }, event="error")
    assert "data:" in error_event
    parsed_error = json.loads(error_event.split("data:")[1].strip())
    assert parsed_error["error"] == "Something went wrong"


def test_chat_stream_ping_event_format(client, db_session):
    """Verify _sse_event formats ping events with event: ping and correct data payload."""
    from src.api.chat_router import _sse_event

    ping_event = _sse_event({"type": "ping"}, event="ping")
    assert "event: ping" in ping_event
    assert "data:" in ping_event
    parsed = json.loads(ping_event.split("data:")[1].strip())
    assert parsed["type"] == "ping"


def test_chat_stream_heartbeat_during_streaming(client, db_session, mock_agent):
    """Verify heartbeat ping events are emitted during long-running SSE streams.

    Creates a stream of 200 tokens at 100ms/token = ~20 seconds, which exceeds
    the 15-second heartbeat interval. At least one ping event must appear
    before the done event.

    This test initially FAILS until T02 implements SSE heartbeat pings.
    After T02, heartbeat pings every 15s will cause this to pass.
    """
    _, _, headers = _make_auth_headers(
        db_session, "heartbeat_user@example.com", "password123"
    )
    # 200 tokens at 100ms each = ~20 seconds stream — exceeds 15s heartbeat interval
    tokens = [f"token{i} " for i in range(200)]
    chunks = _make_stream_chunks(tokens)
    mock_client = _make_slow_mock_client(chunks, delay_per_chunk_ms=100)

    mock_agent.create_agent.return_value = mock_client

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"query": "Long response"},
        headers=headers,
        timeout=30,
    ) as resp:
        assert resp.status_code == 200
        lines = list(resp.iter_lines())

    seen_ping = False
    seen_done = False
    ping_before_done = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("event:"):
            event_name = stripped[len("event:") :].strip()
        elif stripped.startswith("data:") and stripped != "data:":
            data_str = stripped[len("data:") :].strip()
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            if event_name == "ping":
                seen_ping = True
                # Mark that a ping was seen before done
                if not seen_done:
                    ping_before_done = True
            if data.get("done") is True:
                seen_done = True

    assert seen_ping, (
        "Expected at least one 'event: ping' SSE event during a ~20s stream. "
        "Heartbeat pings are not being emitted. (T02: SSE heartbeat pings not implemented)"
    )
    assert ping_before_done, (
        "Expected at least one ping event to appear before the done event. "
        "Heartbeat pings may be emitted after done instead of during streaming."
    )


def test_chat_stream_tool_call_sse_events(client, db_session, mock_agent):
    """Verify SSE stream emits tool_call events when the agent executes a tool.

    Mocks a turn that returns finish_reason='tool_calls', then a second turn with
    the final response. The SSE stream must include at least one event with
    event: tool_call (or similar) before the done event.

    This test initially FAILS until T03 implements tool_call SSE event emission.
    After T03, the streaming generator will yield tool_call events when a tool
    is invoked, causing this test to pass.
    """
    _, _, headers = _make_auth_headers(
        db_session, "toolcall_user@example.com", "password123"
    )
    chunks, expected_tool_result = _make_tool_call_stream_chunks_with_result(
        tool_name="search_legal_knowledge",
        tool_args='{"query": "education law"}',
        tool_result="Article 5: Education law applies...",
        final_response="Based on the education law...",
    )
    # Use _make_slow_mock_client with fast delivery (1ms) — the async structure
    # (AsyncMock + async_client) is required because streaming.py awaits
    # client.async_client.chat.completions.create(...)
    mock_client = _make_slow_mock_client(chunks, delay_per_chunk_ms=1)

    mock_agent.create_agent.return_value = mock_client

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"query": "What does the education law say?"},
        headers=headers,
    ) as resp:
        assert resp.status_code == 200
        lines = list(resp.iter_lines())

    tool_call_events = []
    done_seen = False

    current_event = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("event:"):
            current_event = stripped[len("event:") :].strip()
        elif stripped.startswith("data:") and stripped != "data:":
            data_str = stripped[len("data:") :].strip()
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            if data.get("done") is True:
                done_seen = True
                current_event = None
            # Collect any tool_call event
            if current_event and "tool_call" in current_event:
                tool_call_events.append({"event": current_event, "data": data})

    assert len(tool_call_events) >= 1, (
        "Expected at least one SSE event with event: tool_call (or similar) "
        "when the agent executes a tool. No tool_call SSE events found in stream. "
        "(T03: tool_call SSE event emission not implemented)"
    )


def test_chat_stream_sse_streaming_response(client, db_session, mock_agent):
    """Verify SSE streaming response actually produces complete token stream via the endpoint."""
    _, _, headers = _make_auth_headers(db_session, "sse_full@example.com", "password123")
    tokens = ["A", "B", "C"]
    mock_client = _make_mock_client(_make_stream_chunks(tokens))

    mock_agent.create_agent.return_value = mock_client
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"query": "ABC test"},
        headers=headers,
    ) as resp:
        assert resp.status_code == 200

        full_body = resp.read().decode("utf-8")

    # Verify all tokens appear in the SSE stream
    for token in tokens:
        assert f'"token": "{token}"' in full_body or f'"token":"{token}"' in full_body

    # Verify done marker appears
    assert '"done": true' in full_body or '"done":true' in full_body
