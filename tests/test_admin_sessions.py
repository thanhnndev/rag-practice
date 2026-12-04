"""Tests for admin session and message detail endpoints."""
from datetime import datetime, timezone

import bcrypt
from passlib.context import CryptContext

from src.core.auth import create_access_token
from src.db.models import ChatMessage, ChatSession, MessageRole, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _admin_jwt(email="admin@example.com"):
    """Generate admin JWT directly to avoid rate limiting from login calls."""
    return create_access_token(data={"sub": email})


def _user_jwt(email="testuser@example.com"):
    """Generate regular user JWT."""
    return create_access_token(data={"sub": email})


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def test_admin_list_sessions_200(client, db_session, admin_user):
    """Admin can list sessions for a user with message count and token sums."""
    # Create a target user and their sessions
    target_user = User(
        email="target@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(target_user)
    db_session.commit()
    db_session.refresh(target_user)

    # Create two sessions
    session1 = ChatSession(user_id=target_user.id, title="Session 1")
    session2 = ChatSession(user_id=target_user.id, title="Session 2")
    db_session.add_all([session1, session2])
    db_session.commit()
    db_session.refresh(session1)
    db_session.refresh(session2)

    # Add messages with token data to session1
    msg1 = ChatMessage(
        session_id=session1.id,
        role=MessageRole.user,
        content="Hello",
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
    )
    msg2 = ChatMessage(
        session_id=session1.id,
        role=MessageRole.assistant,
        content="Hi there",
        prompt_tokens=5,
        completion_tokens=10,
        total_tokens=15,
    )
    db_session.add_all([msg1, msg2])
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        f"/api/admin/users/{target_user.id}/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2

    # Find session1 item (it has messages)
    s1_item = next(i for i in data["items"] if i["title"] == "Session 1")
    assert s1_item["message_count"] == 2
    assert s1_item["total_tokens"] == 45  # 30 + 15
    assert s1_item["user_email"] == "target@example.com"


def test_admin_list_all_sessions_200(client, db_session, admin_user):
    """Admin can list all users' sessions (global) with correct totals per row."""
    u1 = User(
        email="all-a@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    u2 = User(
        email="all-b@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add_all([u1, u2])
    db_session.commit()
    db_session.refresh(u1)
    db_session.refresh(u2)

    s_u1 = ChatSession(user_id=u1.id, title="Alpha chat")
    s_u2 = ChatSession(user_id=u2.id, title="Beta chat")
    db_session.add_all([s_u1, s_u2])
    db_session.commit()
    db_session.refresh(s_u1)

    db_session.add(
        ChatMessage(
            session_id=s_u1.id,
            role=MessageRole.user,
            content="x",
            prompt_tokens=2,
            completion_tokens=3,
            total_tokens=5,
        )
    )
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/sessions?skip=0&limit=10",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 2
    titles = {i["title"] for i in data["items"]}
    assert "Alpha chat" in titles
    assert "Beta chat" in titles
    alpha = next(i for i in data["items"] if i["title"] == "Alpha chat")
    assert alpha["message_count"] == 1
    assert alpha["total_tokens"] == 5
    assert alpha["user_email"] == "all-a@example.com"


def test_admin_list_all_sessions_search_by_email(client, db_session, admin_user):
    """Global list search filters by owner email."""
    u = User(
        email="searchme_unique@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    s = ChatSession(user_id=u.id, title="Secret title xyz")
    db_session.add(s)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/sessions?search=searchme_unique",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert all("searchme_unique" in i["user_email"] for i in data["items"])


def test_admin_list_all_sessions_rejects_non_admin(client, test_user):
    """Global sessions list returns 403 for non-admin."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_list_sessions_pagination(client, db_session, admin_user):
    """List endpoint respects skip/limit and returns correct total."""
    user = User(
        email="paginated@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Create 5 sessions
    for i in range(5):
        s = ChatSession(user_id=user.id, title=f"Session {i}")
        db_session.add(s)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        f"/api/admin/users/{user.id}/sessions?skip=2&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 5
    assert len(data["items"]) == 2
    assert data["skip"] == 2
    assert data["limit"] == 2


def test_admin_list_sessions_empty_user(client, db_session, admin_user):
    """List returns empty list for user with no sessions."""
    user = User(
        email="empty@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    token = _admin_jwt()
    resp = client.get(
        f"/api/admin/users/{user.id}/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


def test_admin_get_session_detail_200(client, db_session, admin_user):
    """Admin can get session detail with token counts."""
    user = User(
        email="detail@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Detail Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    # Add a message with tokens
    msg = ChatMessage(
        session_id=session.id,
        role=MessageRole.user,
        content="What is AI?",
        prompt_tokens=100,
        completion_tokens=200,
        total_tokens=300,
    )
    db_session.add(msg)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        f"/api/admin/sessions/{session.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == session.id
    assert data["user_id"] == user.id
    assert data["user_email"] == "detail@example.com"
    assert data["title"] == "Detail Session"
    assert data["message_count"] == 1
    assert data["total_tokens"] == 300


def test_admin_get_session_detail_404(client, db_session, admin_user):
    """Session detail returns 404 for non-existent session."""
    token = _admin_jwt()
    resp = client.get(
        "/api/admin/sessions/nonexistent-session-id",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_admin_get_messages_200(client, db_session, admin_user):
    """Admin can get full message thread with token fields."""
    user = User(
        email="msgs@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Message Thread")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    # Add 3 messages in order
    msg1 = ChatMessage(
        session_id=session.id,
        role=MessageRole.user,
        content="Hello",
        prompt_tokens=5,
        completion_tokens=10,
        total_tokens=15,
    )
    msg2 = ChatMessage(
        session_id=session.id,
        role=MessageRole.assistant,
        content="Hi!",
        prompt_tokens=3,
        completion_tokens=7,
        total_tokens=10,
    )
    msg3 = ChatMessage(
        session_id=session.id,
        role=MessageRole.user,
        content="Thanks",
        prompt_tokens=2,
        completion_tokens=5,
        total_tokens=7,
    )
    db_session.add_all([msg1, msg2, msg3])
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        f"/api/admin/sessions/{session.id}/messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 3

    # Verify oldest-first ordering
    assert data[0]["content"] == "Hello"
    assert data[1]["content"] == "Hi!"
    assert data[2]["content"] == "Thanks"

    # Verify token fields are present
    assert data[0]["prompt_tokens"] == 5
    assert data[0]["completion_tokens"] == 10
    assert data[0]["total_tokens"] == 15
    assert data[1]["total_tokens"] == 10
    assert data[2]["total_tokens"] == 7


def test_admin_get_messages_404(client, db_session, admin_user):
    """Messages endpoint returns 404 for non-existent session."""
    token = _admin_jwt()
    resp = client.get(
        "/api/admin/sessions/nonexistent-session-id/messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# RBAC — all three endpoints require admin
# ---------------------------------------------------------------------------


def test_admin_list_sessions_rejects_unauthenticated(client):
    """List sessions returns 401 without token."""
    resp = client.get("/api/admin/users/any-user/sessions")
    assert resp.status_code == 401


def test_admin_list_sessions_rejects_non_admin(client, test_user):
    """List sessions returns 403 for non-admin user."""
    token = _user_jwt()
    resp = client.get(
        f"/api/admin/users/{test_user['id']}/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_get_session_rejects_unauthenticated(client):
    """Get session detail returns 401 without token."""
    resp = client.get("/api/admin/sessions/any-session/messages")
    assert resp.status_code == 401


def test_admin_get_session_rejects_non_admin(client, test_user):
    """Get session detail returns 403 for non-admin user."""
    token = _user_jwt()
    resp = client.get(
        f"/api/admin/sessions/any-session",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_get_messages_rejects_unauthenticated(client):
    """Get session messages returns 401 without token."""
    resp = client.get("/api/admin/sessions/any-session/messages")
    assert resp.status_code == 401


def test_admin_get_messages_rejects_non_admin(client, test_user):
    """Get session messages returns 403 for non-admin user."""
    token = _user_jwt()
    resp = client.get(
        f"/api/admin/sessions/any-session/messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
