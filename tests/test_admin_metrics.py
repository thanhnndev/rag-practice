"""Tests for GET /api/admin/metrics/enhanced endpoint."""
from datetime import datetime, timedelta, timezone

import pytest

from src.core.auth import create_access_token
from src.db.models import AuditLog, ChatMessage, ChatSession


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _admin_jwt(email="admin@example.com"):
    """Generate admin JWT directly, avoiding rate limiting from login."""
    return create_access_token(data={"sub": email})


def _user_jwt(email="testuser@example.com"):
    """Generate non-admin JWT directly."""
    return create_access_token(data={"sub": email})


def _seed_session_with_data(db_session, admin_user):
    """Create a session + messages + audit logs within the last 7 days."""
    session = ChatSession(
        user_id=admin_user["id"],
        title="Test Session",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    now = datetime.now(timezone.utc)
    messages = [
        ChatMessage(
            session_id=session.id,
            role="user",
            content="Hello",
            total_tokens=100,
            created_at=now - timedelta(hours=2),
        ),
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content="Hi there!",
            total_tokens=200,
            created_at=now - timedelta(hours=1),
        ),
    ]
    for m in messages:
        db_session.add(m)

    logs = [
        AuditLog(
            user_id=admin_user["id"],
            request_id="req-001",
            method="GET",
            path="/api/chat/stream",
            status_code=200,
            duration_ms=120.0,
            timestamp=now - timedelta(hours=3),
        ),
        AuditLog(
            user_id=admin_user["id"],
            request_id="req-002",
            method="POST",
            path="/api/chat/stream",
            status_code=200,
            duration_ms=150.0,
            timestamp=now - timedelta(hours=2),
        ),
        AuditLog(
            user_id=admin_user["id"],
            request_id="req-003",
            method="POST",
            path="/api/chat/stream",
            status_code=400,
            duration_ms=80.0,
            timestamp=now - timedelta(hours=1),
        ),
        AuditLog(
            user_id=admin_user["id"],
            request_id="req-004",
            method="GET",
            path="/api/admin/metrics",
            status_code=401,
            duration_ms=30.0,
            timestamp=now,
        ),
    ]
    for log in logs:
        db_session.add(log)

    db_session.commit()
    return session, messages, logs


# ---------------------------------------------------------------------------
# Test: 200 with all fields present
# ---------------------------------------------------------------------------

def test_enhanced_metrics_200_all_fields(client, db_session, admin_user):
    """Endpoint returns 200 with all required fields populated."""
    _seed_session_with_data(db_session, admin_user)
    token = _admin_jwt()

    response = client.get(
        "/api/admin/metrics/enhanced",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["window"] == "7d"
    assert "sample_count" in data
    assert "response_times" in data
    assert "token_trend" in data
    assert "session_trend" in data
    assert "error_rates" in data
    assert "top_endpoints" in data

    rt = data["response_times"]
    assert "p50" in rt
    assert "p95" in rt
    assert "p99" in rt
    assert isinstance(rt["p50"], (float, int)) or rt["p50"] is None
    assert isinstance(rt["p95"], (float, int)) or rt["p95"] is None
    assert isinstance(rt["p99"], (float, int)) or rt["p99"] is None

    assert isinstance(data["token_trend"], list)
    for pt in data["token_trend"]:
        assert "date" in pt
        assert "tokens" in pt

    assert isinstance(data["session_trend"], list)
    for pt in data["session_trend"]:
        assert "date" in pt
        assert "sessions" in pt

    assert isinstance(data["error_rates"], list)
    for er in data["error_rates"]:
        assert "path" in er
        assert "total" in er
        assert "errors" in er
        assert "error_rate" in er
        assert 0.0 <= er["error_rate"] <= 1.0

    assert isinstance(data["top_endpoints"], list)
    for ep in data["top_endpoints"]:
        assert "path" in ep
        assert "request_count" in ep


# ---------------------------------------------------------------------------
# Test: 401 unauthenticated
# ---------------------------------------------------------------------------

def test_enhanced_metrics_401_unauthenticated(client, db_session, admin_user):
    """Endpoint returns 401 when no auth token is provided."""
    response = client.get("/api/admin/metrics/enhanced")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Test: 403 non-admin user
# ---------------------------------------------------------------------------

def test_enhanced_metrics_403_non_admin(client, db_session, test_user):
    """Endpoint returns 403 when authenticated as a non-admin user."""
    token = _user_jwt()
    response = client.get(
        "/api/admin/metrics/enhanced",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Test: empty data gracefully handles null p50/p95/p99
# ---------------------------------------------------------------------------

def test_enhanced_metrics_empty_data(client, db_session, admin_user):
    """With no audit logs, p50/p95/p99 are null and no errors are raised."""
    token = _admin_jwt()
    response = client.get(
        "/api/admin/metrics/enhanced",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["window"] == "7d"
    assert data["sample_count"] == 0

    rt = data["response_times"]
    assert rt["p50"] is None
    assert rt["p95"] is None
    assert rt["p99"] is None

    assert data["token_trend"] == []
    assert data["session_trend"] == []
    assert data["error_rates"] == []
    assert data["top_endpoints"] == []


# ---------------------------------------------------------------------------
# Test: window parameter (7d vs 30d)
# ---------------------------------------------------------------------------

def test_enhanced_metrics_window_7d(client, db_session, admin_user):
    """window=7d returns valid response."""
    _seed_session_with_data(db_session, admin_user)
    token = _admin_jwt()

    response = client.get(
        "/api/admin/metrics/enhanced?window=7d",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["window"] == "7d"


def test_enhanced_metrics_window_30d(client, db_session, admin_user):
    """window=30d returns valid response."""
    _seed_session_with_data(db_session, admin_user)
    token = _admin_jwt()

    response = client.get(
        "/api/admin/metrics/enhanced?window=30d",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["window"] == "30d"


def test_enhanced_metrics_invalid_window(client, db_session, admin_user):
    """Invalid window value returns 422."""
    token = _admin_jwt()
    response = client.get(
        "/api/admin/metrics/enhanced?window=90d",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422

