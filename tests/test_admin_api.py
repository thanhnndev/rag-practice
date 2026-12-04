"""Comprehensive tests for admin management API endpoints."""
import secrets

import bcrypt
from passlib.context import CryptContext

from src.core.auth import create_access_token, hash_password
from src.db.models import ApiKey, ChatMessage, ChatSession, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _admin_jwt(email="admin@example.com"):
    """Generate JWT directly to avoid rate limiting from login calls."""
    return create_access_token(data={"sub": email})


def _user_jwt(email="testuser@example.com"):
    """Generate JWT directly to avoid rate limiting from login calls."""
    return create_access_token(data={"sub": email})


# ---------------------------------------------------------------------------
# RBAC — 403 for non-admin on all admin endpoints
# ---------------------------------------------------------------------------

def test_admin_list_users_rejects_non_admin(client, test_user):
    token = _user_jwt()
    resp = client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


def test_admin_create_user_rejects_non_admin(client, test_user):
    token = _user_jwt()
    resp = client.post(
        "/api/admin/users",
        json={"email": "evil@example.com", "password": "password123"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_update_user_rejects_non_admin(client, test_user, admin_user):
    token = _user_jwt()
    resp = client.put(
        f"/api/admin/users/{test_user['id']}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_create_key_rejects_non_admin(client, test_user):
    token = _user_jwt()
    resp = client.post(
        f"/api/admin/keys",
        json={"user_id": test_user["id"], "name": "evil-key"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_delete_key_rejects_non_admin(client, db_session, test_user):
    # Create a key for the user
    raw_key = secrets.token_urlsafe(32)
    key_hash = bcrypt.hashpw(raw_key.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    api_key = ApiKey(
        user_id=test_user["id"],
        key_hash=key_hash,
        name="test-key",
    )
    db_session.add(api_key)
    db_session.commit()

    token = _user_jwt()
    resp = client.delete(
        f"/api/admin/keys/{api_key.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_metrics_rejects_non_admin(client, test_user):
    token = _user_jwt()
    resp = client.get(
        "/api/admin/metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_tracing_rejects_non_admin(client, test_user):
    token = _user_jwt()
    resp = client.get(
        "/api/admin/tracing",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/admin/users — paginated list, excludes hashed_password
# ---------------------------------------------------------------------------

def test_admin_list_users(client, admin_user, db_session):
    token = _admin_jwt()

    # Create a couple of users
    for i in range(3):
        u = User(
            email=f"user{i}@example.com",
            hashed_password=pwd_context.hash("password123"),
            role="user",
            is_active=True,
        )
        db_session.add(u)
    db_session.commit()

    resp = client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert "items" in data
    assert "total" in data
    assert "skip" in data
    assert "limit" in data
    assert data["total"] >= 4  # 3 we just created + admin_user
    assert data["skip"] == 0
    assert data["limit"] == 20

    # Verify hashed_password is NOT in any item
    for item in data["items"]:
        assert "hashed_password" not in item
        assert "id" in item
        assert "email" in item
        assert "role" in item
        assert "is_active" in item


def test_admin_list_users_pagination(client, admin_user, db_session):
    token = _admin_jwt()

    # Create 5 users
    for i in range(5):
        u = User(
            email=f"paginated{i}@example.com",
            hashed_password=pwd_context.hash("password123"),
            role="user",
            is_active=True,
        )
        db_session.add(u)
    db_session.commit()

    resp = client.get(
        "/api/admin/users?skip=0&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 2
    assert data["total"] >= 6  # 5 + admin_user
    assert data["skip"] == 0
    assert data["limit"] == 2


# ---------------------------------------------------------------------------
# POST /api/admin/users — create user, returns 201, rejects duplicate
# ---------------------------------------------------------------------------

def test_admin_create_user(client, admin_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/users",
        json={
            "email": "newadminuser@example.com",
            "password": "strongpassword123",
            "role": "user",
            "is_active": True,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "newadminuser@example.com"
    assert data["role"] == "user"
    assert data["is_active"] is True
    assert "id" in data
    assert "hashed_password" not in data


def test_admin_create_user_with_admin_role(client, admin_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/users",
        json={
            "email": "secondadmin@example.com",
            "password": "strongpassword123",
            "role": "admin",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"


def test_admin_create_user_rejects_duplicate(client, admin_user):
    token = _admin_jwt()

    payload = {
        "email": "dup-admin@example.com",
        "password": "strongpassword123",
    }

    resp1 = client.post(
        "/api/admin/users",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp1.status_code == 201

    resp2 = client.post(
        "/api/admin/users",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp2.status_code == 400
    assert "already" in resp2.json()["detail"].lower()


def test_admin_create_user_rejects_weak_password(client, admin_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/users",
        json={
            "email": "weakpass@example.com",
            "password": "short",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_admin_create_user_rejects_invalid_role(client, admin_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/users",
        json={
            "email": "badrole@example.com",
            "password": "strongpassword123",
            "role": "superadmin",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400
    assert "Invalid role" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# PUT /api/admin/users/{id} — toggle is_active and role
# ---------------------------------------------------------------------------

def test_admin_update_user_toggle_active(client, admin_user, db_session):
    token = _admin_jwt()

    # Create a user to update
    user = User(
        email="toggle-user@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    resp = client.put(
        f"/api/admin/users/{user.id}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


def test_admin_update_user_change_role(client, admin_user, db_session):
    token = _admin_jwt()

    user = User(
        email="rolechange@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    resp = client.put(
        f"/api/admin/users/{user.id}",
        json={"role": "admin"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"


def test_admin_update_user_not_found(client, admin_user):
    token = _admin_jwt()

    resp = client.put(
        "/api/admin/users/nonexistent-id",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


def test_admin_update_user_invalid_role(client, admin_user, db_session):
    token = _admin_jwt()

    user = User(
        email="bad-role-user@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    resp = client.put(
        f"/api/admin/users/{user.id}",
        json={"role": "wizard"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400
    assert "Invalid role" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# POST /api/admin/keys — create key for specified user
# ---------------------------------------------------------------------------

def test_admin_create_key_for_user(client, admin_user, test_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/keys",
        json={"user_id": test_user["id"], "name": "admin-created-key"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["raw_key"] is not None
    assert len(data["raw_key"]) > 0
    assert data["name"] == "admin-created-key"
    assert "id" in data


def test_admin_create_key_user_not_found(client, admin_user):
    token = _admin_jwt()

    resp = client.post(
        "/api/admin/keys",
        json={"user_id": "nonexistent-user-id", "name": "orphan-key"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/admin/keys/{id} — soft-delete key
# ---------------------------------------------------------------------------

def test_admin_delete_key(client, admin_user, db_session, test_user):
    token = _admin_jwt()

    # Create a key
    raw_key = secrets.token_urlsafe(32)
    key_hash = bcrypt.hashpw(raw_key.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    api_key = ApiKey(
        user_id=test_user["id"],
        key_hash=key_hash,
        name="to-delete",
        is_active=True,
    )
    db_session.add(api_key)
    db_session.commit()
    db_session.refresh(api_key)

    resp = client.delete(
        f"/api/admin/keys/{api_key.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 204

    # Verify key is soft-deleted
    db_session.refresh(api_key)
    assert api_key.is_active is False


def test_admin_delete_key_not_found(client, admin_user):
    token = _admin_jwt()

    resp = client.delete(
        "/api/admin/keys/nonexistent-key-id",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /api/admin/metrics — returns counts
# ---------------------------------------------------------------------------

def test_admin_metrics(client, admin_user):
    token = _admin_jwt()

    resp = client.get(
        "/api/admin/metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "user_count" in data
    assert "active_key_count" in data
    assert "session_count" in data
    assert "message_count" in data
    assert data["user_count"] >= 1  # at least the admin user
    assert isinstance(data["active_key_count"], int)
    assert isinstance(data["session_count"], int)
    assert isinstance(data["message_count"], int)


def test_admin_metrics_reflects_data(client, admin_user, db_session):
    token = _admin_jwt()

    # Add a session and message
    user = User(
        email="metrics-test@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(
        user_id=user.id,
        title="Metrics test session",
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg = ChatMessage(
        session_id=session.id,
        role="user",
        content="Hello",
    )
    db_session.add(msg)
    db_session.commit()

    resp = client.get(
        "/api/admin/metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_count"] >= 1
    assert data["message_count"] >= 1


# ---------------------------------------------------------------------------
# GET /api/admin/tracing — real AuditLog data
# ---------------------------------------------------------------------------

def test_admin_tracing_returns_real_data(client, admin_user, db_session):
    """Tracing endpoint returns real AuditLog entries."""
    token = _admin_jwt()

    # Seed audit log entries
    from src.db.models import AuditLog
    from datetime import datetime, timezone
    for i in range(3):
        log = AuditLog(
            user_id=admin_user["id"],
            request_id=f"req-{i:03d}",
            method="GET",
            path=f"/api/chat/{i}",
            status_code=200,
            duration_ms=50.0 + i * 10,
            ip="127.0.0.1",
            timestamp=datetime.now(timezone.utc),
        )
        db_session.add(log)
    db_session.commit()

    resp = client.get(
        "/api/admin/tracing",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "entries" in data
    assert "total" in data
    assert data["total"] == 3
    assert len(data["entries"]) == 3

    entry = data["entries"][0]
    assert "request_id" in entry
    assert "endpoint" in entry
    assert "method" in entry
    assert "status_code" in entry
    assert "duration_ms" in entry
    assert "timestamp" in entry
    assert entry["method"] == "GET"
    assert entry["status_code"] == 200


def test_admin_tracing_empty_when_no_logs(client, admin_user):
    """Tracing returns empty list when no audit logs exist."""
    token = _admin_jwt()

    resp = client.get(
        "/api/admin/tracing",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["entries"] == []


def test_admin_tracing_pagination(client, admin_user, db_session):
    """Tracing supports pagination via offset/limit."""
    token = _admin_jwt()

    from src.db.models import AuditLog
    from datetime import datetime, timezone
    for i in range(5):
        db_session.add(AuditLog(
            user_id=admin_user["id"],
            request_id=f"pag-{i:03d}",
            method="POST",
            path="/api/chat",
            status_code=200,
            duration_ms=100.0,
            ip="127.0.0.1",
            timestamp=datetime.now(timezone.utc),
        ))
    db_session.commit()

    resp = client.get(
        "/api/admin/tracing?limit=2&offset=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 5
    assert len(data["entries"]) == 2


def test_admin_tracing_filter_by_method(client, admin_user, db_session):
    """Tracing can filter by HTTP method."""
    token = _admin_jwt()

    from src.db.models import AuditLog
    from datetime import datetime, timezone
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="m1", method="GET",
        path="/api/health", status_code=200, duration_ms=5.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="m2", method="POST",
        path="/api/chat", status_code=200, duration_ms=150.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.commit()

    resp = client.get(
        "/api/admin/tracing?method=GET",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["entries"][0]["method"] == "GET"


def test_admin_tracing_filter_by_status_code(client, admin_user, db_session):
    """Tracing can filter by status code."""
    token = _admin_jwt()

    from src.db.models import AuditLog
    from datetime import datetime, timezone
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="s1", method="GET",
        path="/api/health", status_code=200, duration_ms=5.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="s2", method="GET",
        path="/api/missing", status_code=404, duration_ms=2.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.commit()

    resp = client.get(
        "/api/admin/tracing?status_code=404",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["entries"][0]["status_code"] == 404


def test_admin_tracing_filter_by_path(client, admin_user, db_session):
    """Tracing can filter by path (partial match)."""
    token = _admin_jwt()

    from src.db.models import AuditLog
    from datetime import datetime, timezone
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="p1", method="GET",
        path="/api/chat/sessions", status_code=200, duration_ms=30.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.add(AuditLog(
        user_id=admin_user["id"], request_id="p2", method="GET",
        path="/api/health", status_code=200, duration_ms=5.0,
        ip="127.0.0.1", timestamp=datetime.now(timezone.utc),
    ))
    db_session.commit()

    resp = client.get(
        "/api/admin/tracing?path=/api/health",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert "health" in data["entries"][0]["endpoint"]


def test_admin_tracing_limit_validation(client, admin_user):
    """Tracing rejects invalid limit/offset values."""
    token = _admin_jwt()

    resp = client.get(
        "/api/admin/tracing?limit=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422

    resp = client.get(
        "/api/admin/tracing?offset=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/admin/pipeline — Qdrant URL configuration
# ---------------------------------------------------------------------------

def test_qdrant_base_url_accepts_full_url():
    from src.core.config import build_http_base_url

    assert build_http_base_url("http://qdrant:6333", 6333) == "http://qdrant:6333"


def test_qdrant_base_url_accepts_bare_host():
    from src.core.config import build_http_base_url

    assert build_http_base_url("qdrant", 6333) == "http://qdrant:6333"


def test_qdrant_base_url_accepts_host_with_port():
    from src.core.config import build_http_base_url

    assert build_http_base_url("qdrant:6333", 6333) == "http://qdrant:6333"


# ---------------------------------------------------------------------------
# Admin can manage ALL users, not just own
# ---------------------------------------------------------------------------

def test_admin_can_manage_other_users(client, admin_user, db_session):
    """Admin can update users they didn't create — admin isolation."""
    token = _admin_jwt()

    # Create a user via direct DB insertion (simulating another admin or seed)
    other_user = User(
        email="other-user@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)

    # Admin deactivates this user
    resp = client.put(
        f"/api/admin/users/{other_user.id}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False

    # Verify in DB
    db_session.refresh(other_user)
    assert other_user.is_active is False


def test_admin_unauthenticated_access(client):
    """Call admin endpoint with no auth, expect 401."""
    resp = client.get("/api/admin/users")
    assert resp.status_code == 401
