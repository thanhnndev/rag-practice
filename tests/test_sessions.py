"""Comprehensive test suite for session CRUD and user isolation.

Covers: session create/list/view/delete, message add/list, user isolation
(cross-user 404s), cascade deletes, and unauthenticated access (401).
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.auth import create_access_token
from src.db.database import Base, get_db
from src.main import app
from src.db.models import User, ChatMessage

# ---------------------------------------------------------------------------
# Test DB configuration — uses a separate file from test_auth.db
# ---------------------------------------------------------------------------

TEST_DB_PATH = Path(__file__).parent / "test_sessions.db"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ---------------------------------------------------------------------------
# Database fixtures (local to this file — fresh DB per test)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="function")
def db_engine():
    """Create a fresh SQLite engine per test with full schema."""
    engine = create_engine(
        "sqlite:///./tests/test_sessions.db",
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_user(db_session, email, password, role="user", is_active=True):
    """Create a User directly in the test DB and return the ORM object."""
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
    rate-limited login endpoint. The SlowAPIMiddleware captures the limiter
    at __init__ time and does not re-read app.state.limiter, so replacing
    the limiter has no effect on already-registered middleware (MEM014).
    """
    user = _create_user(db_session, email, password)
    token = create_access_token(data={"sub": user.email})
    return user, token, {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Session CRUD tests
# ---------------------------------------------------------------------------

def test_create_session(client, db_session):
    """POST /api/sessions/ with title, expect 201."""
    user, _, headers = _make_auth_headers(db_session, "alice@example.com", "password123")

    resp = client.post(
        "/api/sessions/",
        json={"title": "My Session"},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "My Session"
    assert data["user_id"] == user.id
    assert "id" in data
    assert "created_at" in data


def test_create_session_without_title(client, db_session):
    """POST /api/sessions/ without title field, expect 422."""
    _, _, headers = _make_auth_headers(db_session, "bob@example.com", "password123")

    resp = client.post(
        "/api/sessions/",
        json={},
        headers=headers,
    )
    assert resp.status_code == 422


def test_list_sessions(client, db_session):
    """Create 2 sessions, GET /api/sessions/, expect 2."""
    _, _, headers = _make_auth_headers(db_session, "carol@example.com", "password123")

    client.post("/api/sessions/", json={"title": "Session 1"}, headers=headers)
    client.post("/api/sessions/", json={"title": "Session 2"}, headers=headers)

    resp = client.get("/api/sessions/", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2


def test_view_session(client, db_session):
    """GET /api/sessions/{id}, expect 200 with correct data."""
    _, _, headers = _make_auth_headers(db_session, "dave@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "View Me"}, headers=headers,
    )
    session_id = create_resp.json()["id"]

    resp = client.get(f"/api/sessions/{session_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["title"] == "View Me"
    assert resp.json()["id"] == session_id


def test_view_session_not_found(client, db_session):
    """GET /api/sessions/{non-existent-id}, expect 404."""
    _, _, headers = _make_auth_headers(db_session, "eve@example.com", "password123")

    resp = client.get(
        "/api/sessions/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# User isolation tests
# ---------------------------------------------------------------------------

def test_user_isolation_cannot_view(client, db_session):
    """User A creates a session, User B GETs it, expect 404."""
    # User A creates
    user_a, _, headers_a = _make_auth_headers(db_session, "isol_a@example.com", "password123")
    create_resp = client.post(
        "/api/sessions/", json={"title": "Private"}, headers=headers_a,
    )
    session_id = create_resp.json()["id"]

    # User B tries to view
    _, _, headers_b = _make_auth_headers(db_session, "isol_b@example.com", "password123")
    resp = client.get(f"/api/sessions/{session_id}", headers=headers_b)
    assert resp.status_code == 404


def test_user_isolation_cannot_delete(client, db_session):
    """User A creates a session, User B DELETEs it, expect 404."""
    user_a, _, headers_a = _make_auth_headers(db_session, "del_a@example.com", "password123")
    create_resp = client.post(
        "/api/sessions/", json={"title": "Keep"}, headers=headers_a,
    )
    session_id = create_resp.json()["id"]

    _, _, headers_b = _make_auth_headers(db_session, "del_b@example.com", "password123")
    resp = client.delete(f"/api/sessions/{session_id}", headers=headers_b)
    assert resp.status_code == 404

    # Verify session still exists for User A
    verify = client.get(f"/api/sessions/{session_id}", headers=headers_a)
    assert verify.status_code == 200


def test_user_isolation_list_separate(client, db_session):
    """User A has 2 sessions, User B has 1. B sees only 1."""
    _, _, headers_a = _make_auth_headers(db_session, "list_a@example.com", "password123")
    client.post("/api/sessions/", json={"title": "A-1"}, headers=headers_a)
    client.post("/api/sessions/", json={"title": "A-2"}, headers=headers_a)

    _, _, headers_b = _make_auth_headers(db_session, "list_b@example.com", "password123")
    client.post("/api/sessions/", json={"title": "B-1"}, headers=headers_b)

    resp_b = client.get("/api/sessions/", headers=headers_b)
    assert resp_b.status_code == 200
    assert len(resp_b.json()) == 1
    assert resp_b.json()[0]["title"] == "B-1"


# ---------------------------------------------------------------------------
# Message tests
# ---------------------------------------------------------------------------

def test_add_message(client, db_session):
    """POST /api/sessions/{id}/messages, expect 201."""
    _, _, headers = _make_auth_headers(db_session, "msg_user@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "Msg Session"}, headers=headers,
    )
    session_id = create_resp.json()["id"]

    resp = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"role": "user", "content": "Hello!"},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["role"] == "user"
    assert data["content"] == "Hello!"
    assert data["session_id"] == session_id


def test_list_messages(client, db_session):
    """Add 3 messages, GET messages, expect 3 in order."""
    _, _, headers = _make_auth_headers(db_session, "order@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "Ordered"}, headers=headers,
    )
    session_id = create_resp.json()["id"]

    messages = [
        {"role": "user", "content": "First"},
        {"role": "assistant", "content": "Second"},
        {"role": "user", "content": "Third"},
    ]
    for msg in messages:
        client.post(
            f"/api/sessions/{session_id}/messages",
            json=msg,
            headers=headers,
        )

    resp = client.get(f"/api/sessions/{session_id}/messages", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 3
    assert data[0]["content"] == "First"
    assert data[1]["content"] == "Second"
    assert data[2]["content"] == "Third"


# ---------------------------------------------------------------------------
# Delete & cascade tests
# ---------------------------------------------------------------------------

def test_delete_session(client, db_session):
    """DELETE /api/sessions/{id}, expect 204, then GET returns 404."""
    _, _, headers = _make_auth_headers(db_session, "deleter@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "Delete Me"}, headers=headers,
    )
    session_id = create_resp.json()["id"]

    resp = client.delete(f"/api/sessions/{session_id}", headers=headers)
    assert resp.status_code == 204

    get_resp = client.get(f"/api/sessions/{session_id}", headers=headers)
    assert get_resp.status_code == 404


def test_delete_session_cascade_messages(client, db_session):
    """Create session + 2 messages, delete session, verify both gone via DB query."""
    _, _, headers = _make_auth_headers(db_session, "cascade@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "Cascade"}, headers=headers,
    )
    session_id = create_resp.json()["id"]

    # Add 2 messages
    client.post(
        f"/api/sessions/{session_id}/messages",
        json={"role": "user", "content": "Msg 1"},
        headers=headers,
    )
    client.post(
        f"/api/sessions/{session_id}/messages",
        json={"role": "assistant", "content": "Msg 2"},
        headers=headers,
    )

    # Verify messages exist in DB
    count_before = db_session.execute(
        text("SELECT COUNT(*) FROM chat_messages WHERE session_id = :sid"),
        {"sid": session_id},
    ).scalar()
    assert count_before == 2

    # Delete session
    resp = client.delete(f"/api/sessions/{session_id}", headers=headers)
    assert resp.status_code == 204

    # Verify session gone
    session_count = db_session.execute(
        text("SELECT COUNT(*) FROM chat_sessions WHERE id = :sid"),
        {"sid": session_id},
    ).scalar()
    assert session_count == 0

    # Verify messages gone (cascade)
    msg_count = db_session.execute(
        text("SELECT COUNT(*) FROM chat_messages WHERE session_id = :sid"),
        {"sid": session_id},
    ).scalar()
    assert msg_count == 0


# ---------------------------------------------------------------------------
# Message feedback (thumbs + optional comment)
# ---------------------------------------------------------------------------


def test_patch_feedback_stores_and_preserves_feedback_text(client, db_session):
    """PATCH feedback with optional feedback_text; thumb-only PATCH keeps comment; clear clears both."""
    _, _, headers = _make_auth_headers(db_session, "fb_text@example.com", "password123")

    create_resp = client.post(
        "/api/sessions/", json={"title": "Feedback text session"}, headers=headers
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    msg_resp = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"role": "assistant", "content": "Answer"},
        headers=headers,
    )
    assert msg_resp.status_code == 201
    mid = msg_resp.json()["id"]

    r1 = client.patch(
        f"/api/sessions/{session_id}/messages/{mid}/feedback",
        json={"feedback": -1},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["feedback"] == -1

    r2 = client.patch(
        f"/api/sessions/{session_id}/messages/{mid}/feedback",
        json={"feedback": -1, "feedback_text": "Thiếu trích dẫn nguồn"},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["feedback"] == -1
    assert r2.json()["feedback_text"] == "Thiếu trích dẫn nguồn"

    r3 = client.patch(
        f"/api/sessions/{session_id}/messages/{mid}/feedback",
        json={"feedback": -1},
        headers=headers,
    )
    assert r3.status_code == 200
    assert r3.json()["feedback_text"] == "Thiếu trích dẫn nguồn"

    r4 = client.patch(
        f"/api/sessions/{session_id}/messages/{mid}/feedback",
        json={"feedback": None},
        headers=headers,
    )
    assert r4.status_code == 200
    assert r4.json()["feedback"] is None
    assert r4.json().get("feedback_text") in (None, "")


# ---------------------------------------------------------------------------
# Unauthenticated access tests
# ---------------------------------------------------------------------------

def test_unauthenticated_access(client, db_session):
    """Call session endpoints with no auth header, expect 401."""
    # GET /api/sessions/
    resp = client.get("/api/sessions/")
    assert resp.status_code == 401

    # POST /api/sessions/
    resp = client.post("/api/sessions/", json={"title": "No Auth"})
    assert resp.status_code == 401

    # GET /api/sessions/{id}
    resp = client.get("/api/sessions/some-id")
    assert resp.status_code == 401

    # DELETE /api/sessions/{id}
    resp = client.delete("/api/sessions/some-id")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Trailing slash handling tests
# ---------------------------------------------------------------------------

def test_create_session_without_trailing_slash(client, db_session):
    """POST /api/sessions (no trailing slash) should create directly without 307."""
    user, _, headers = _make_auth_headers(
        db_session, "trailing_slash@example.com", "password123"
    )

    resp = client.post(
        "/api/sessions",
        json={"title": "No Trailing Slash"},
        headers=headers,
        follow_redirects=False,
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "No Trailing Slash"
