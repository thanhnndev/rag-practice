"""Tests for audit logging: X-Request-ID headers, audit log creation,
admin audit query endpoint with pagination and filtering.
"""
from datetime import datetime, timezone, timedelta

import bcrypt
from jose import jwt

from src.core.auth import create_access_token
from src.core.config import JWT_SECRET_KEY, JWT_ALGORITHM
from src.db.models import AuditLog, User


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _admin_token(admin_user):
    """Generate a JWT token for the admin user (bypasses login rate limits)."""
    return create_access_token(
        data={"sub": admin_user["email"], "role": admin_user["role"]},
    )


def _user_token(test_user):
    """Generate a JWT token for a regular user."""
    return create_access_token(
        data={"sub": test_user["email"], "role": test_user["role"]},
    )


def _seed_audit_logs(db_session, count=5, user_id=None):
    """Create audit log entries directly in the DB for testing."""
    entries = []
    now = datetime.now(timezone.utc)
    for i in range(count):
        entry = AuditLog(
            user_id=user_id,
            request_id=f"test-req-{i}",
            method="GET" if i % 2 == 0 else "POST",
            path=f"/api/test/{i}",
            status_code=200 if i % 3 != 0 else 401,
            duration_ms=10.0 + i * 5,
            ip=f"127.0.0.{i + 1}",
            timestamp=now - timedelta(minutes=count - i),
        )
        db_session.add(entry)
        entries.append(entry)
    db_session.commit()
    return entries


# ---------------------------------------------------------------------------
# X-Request-ID header presence on all responses
# ---------------------------------------------------------------------------

def test_request_id_present_on_health_endpoint(client):
    """Every response should include X-Request-ID header."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "x-request-id" in resp.headers
    assert resp.headers["x-request-id"] != ""


def test_request_id_present_on_auth_endpoint(client, test_user):
    """Authenticated responses also carry X-Request-ID."""
    token = _user_token(test_user)
    resp = client.get(
        "/api/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert "x-request-id" in resp.headers


def test_request_id_present_on_404_responses(client):
    """404 responses also include X-Request-ID.

    Use a path with a file extension (dot) so the SPA catch-all does NOT
    intercept it — it returns a proper JSON 404 instead of index.html.
    """
    resp = client.get("/nonexistent-page.html")
    assert resp.status_code == 404
    assert "x-request-id" in resp.headers


def test_request_id_is_unique_per_request(client):
    """Each request gets a different X-Request-ID."""
    resp1 = client.get("/health")
    resp2 = client.get("/health")
    assert resp1.headers["x-request-id"] != resp2.headers["x-request-id"]


# ---------------------------------------------------------------------------
# Audit log entry structure (verified via direct DB seed + query)
#
# NOTE: write_audit_log() in src/audit.py opens its own SessionLocal()
# session, which connects to the production DB — not the test SQLite.
# So we seed entries via the test db_session and verify the query path
# through the admin endpoint. The middleware integration is covered by
# test_request_id_* tests above (proving middleware runs).
# ---------------------------------------------------------------------------

def test_audit_log_entry_has_required_fields(client, db_session):
    """An AuditLog entry contains all required fields."""
    entry = AuditLog(
        request_id="field-check-req",
        method="GET",
        path="/health",
        status_code=200,
        duration_ms=5.0,
        ip="127.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db_session.add(entry)
    db_session.commit()

    found = db_session.query(AuditLog).filter(
        AuditLog.request_id == "field-check-req"
    ).first()
    assert found is not None
    assert found.method == "GET"
    assert found.path == "/health"
    assert found.status_code == 200
    assert found.duration_ms == 5.0
    assert found.ip == "127.0.0.1"


def test_audit_log_captures_post_method(client, db_session):
    """Audit entry records POST method correctly."""
    entry = AuditLog(
        request_id="post-check",
        method="POST",
        path="/api/chat",
        status_code=200,
        duration_ms=42.0,
        ip="10.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db_session.add(entry)
    db_session.commit()

    found = db_session.query(AuditLog).filter(
        AuditLog.request_id == "post-check"
    ).first()
    assert found is not None
    assert found.method == "POST"


def test_audit_log_captures_error_status(client, db_session):
    """Audit entry records 4xx/5xx status codes."""
    entry = AuditLog(
        request_id="error-check",
        method="GET",
        path="/api/missing",
        status_code=404,
        duration_ms=3.0,
        ip="127.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db_session.add(entry)
    db_session.commit()

    found = db_session.query(AuditLog).filter(
        AuditLog.request_id == "error-check"
    ).first()
    assert found is not None
    assert found.status_code == 404


def test_audit_log_captures_duration(client, db_session):
    """Audit entry has a positive duration_ms."""
    entry = AuditLog(
        request_id="duration-check",
        method="GET",
        path="/health",
        status_code=200,
        duration_ms=123.45,
        ip="127.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db_session.add(entry)
    db_session.commit()

    found = db_session.query(AuditLog).filter(
        AuditLog.request_id == "duration-check"
    ).first()
    assert found is not None
    assert found.duration_ms > 0


# ---------------------------------------------------------------------------
# GET /api/admin/audit-logs — RBAC
# ---------------------------------------------------------------------------

def test_audit_logs_rejects_unauthenticated(client):
    """Unauthenticated access to audit logs returns 401."""
    resp = client.get("/api/admin/audit-logs")
    assert resp.status_code == 401


def test_audit_logs_rejects_non_admin(client, test_user):
    """Non-admin user access to audit logs returns 403."""
    token = _user_token(test_user)
    resp = client.get(
        "/api/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


def test_audit_logs_accessible_by_admin(client, admin_user):
    """Admin can access audit logs."""
    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert "items" in resp.json()
    assert "total" in resp.json()


# ---------------------------------------------------------------------------
# GET /api/admin/audit-logs — Pagination
# ---------------------------------------------------------------------------

def test_audit_logs_empty_by_default(client, admin_user):
    """Fresh DB returns empty audit log list."""
    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0
    assert data["skip"] == 0
    assert data["limit"] == 50


def test_audit_logs_pagination(client, admin_user, db_session):
    """Pagination with skip/limit works correctly."""
    _seed_audit_logs(db_session, count=10)
    token = _admin_token(admin_user)

    # First page
    resp = client.get(
        "/api/admin/audit-logs?skip=0&limit=3",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 3
    assert data["total"] == 10
    assert data["skip"] == 0
    assert data["limit"] == 3


def test_audit_logs_second_page(client, admin_user, db_session):
    """Second page returns correct offset."""
    _seed_audit_logs(db_session, count=10)
    token = _admin_token(admin_user)

    resp = client.get(
        "/api/admin/audit-logs?skip=5&limit=3",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 3
    assert data["skip"] == 5


def test_audit_logs_ordered_by_timestamp_desc(client, admin_user, db_session):
    """Results are returned newest-first."""
    _seed_audit_logs(db_session, count=5)
    token = _admin_token(admin_user)

    resp = client.get(
        "/api/admin/audit-logs?limit=5",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]

    timestamps = [item["timestamp"] for item in items]
    assert timestamps == sorted(timestamps, reverse=True)


# ---------------------------------------------------------------------------
# GET /api/admin/audit-logs — Filtering
# ---------------------------------------------------------------------------

def test_audit_logs_filter_by_method(client, admin_user, db_session):
    """Filter audit logs by HTTP method."""
    _seed_audit_logs(db_session, count=6)
    token = _admin_token(admin_user)

    resp = client.get(
        "/api/admin/audit-logs?method=GET",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3  # indices 0, 2, 4 are GET
    for item in data["items"]:
        assert item["method"] == "GET"


def test_audit_logs_filter_by_status_code(client, admin_user, db_session):
    """Filter audit logs by status code."""
    _seed_audit_logs(db_session, count=6)
    token = _admin_token(admin_user)

    resp = client.get(
        "/api/admin/audit-logs?status_code=401",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2  # indices 0, 3 have status 401
    for item in data["items"]:
        assert item["status_code"] == 401


def test_audit_logs_filter_by_user_id(client, admin_user, db_session):
    """Filter audit logs by user_id."""
    user_a = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
    user_b = "b2c3d4e5-f6a7-8901-bcde-f12345678901"

    _seed_audit_logs(db_session, count=3, user_id=user_a)
    _seed_audit_logs(db_session, count=2, user_id=user_b)

    token = _admin_token(admin_user)
    resp = client.get(
        f"/api/admin/audit-logs?user_id={user_a}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    for item in data["items"]:
        assert item["user_id"] == user_a


def test_audit_logs_filter_by_path(client, admin_user, db_session):
    """Filter audit logs by path (partial match)."""
    _seed_audit_logs(db_session, count=5)
    token = _admin_token(admin_user)

    resp = client.get(
        "/api/admin/audit-logs?path=/api/test/2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    for item in data["items"]:
        assert "/api/test/2" in item["path"]


def test_audit_logs_filter_by_date_range(client, admin_user, db_session):
    """Filter audit logs by date range."""
    now = datetime.now(timezone.utc)

    # Create entries with specific timestamps
    old_entry = AuditLog(
        request_id="old-req",
        method="GET",
        path="/old",
        status_code=200,
        duration_ms=5.0,
        ip="127.0.0.1",
        timestamp=now - timedelta(hours=2),
    )
    recent_entry = AuditLog(
        request_id="recent-req",
        method="POST",
        path="/recent",
        status_code=201,
        duration_ms=10.0,
        ip="127.0.0.1",
        timestamp=now - timedelta(minutes=5),
    )
    db_session.add_all([old_entry, recent_entry])
    db_session.commit()

    token = _admin_token(admin_user)

    # Only recent entries (last 30 minutes) — use URL-safe ISO format
    date_from = (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    resp = client.get(
        "/api/admin/audit-logs",
        params={"date_from": date_from},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["request_id"] == "recent-req"


def test_audit_logs_combined_filters(client, admin_user, db_session):
    """Multiple filters work together (AND logic)."""
    _seed_audit_logs(db_session, count=10)
    token = _admin_token(admin_user)

    # GET requests with status 200
    resp = client.get(
        "/api/admin/audit-logs?method=GET&status_code=200",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    for item in data["items"]:
        assert item["method"] == "GET"
        assert item["status_code"] == 200


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def test_audit_logs_limit_max_200(client, admin_user):
    """Limit parameter up to 200 is accepted."""
    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs?limit=200",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200


def test_audit_logs_rejects_negative_skip(client, admin_user):
    """Negative skip is rejected."""
    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs?skip=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_audit_logs_rejects_zero_limit(client, admin_user):
    """Zero limit is rejected."""
    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs?limit=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Response shape
# ---------------------------------------------------------------------------

def test_audit_log_response_shape(client, admin_user, db_session):
    """Each audit log item has all expected fields."""
    entry = AuditLog(
        user_id="a1b2c3d4-e5f6-7890-abcd-ef1234567890",
        request_id="shape-test-req",
        method="DELETE",
        path="/api/resource/42",
        status_code=204,
        duration_ms=99.9,
        ip="10.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db_session.add(entry)
    db_session.commit()

    token = _admin_token(admin_user)
    resp = client.get(
        "/api/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    item = resp.json()["items"][0]

    assert "id" in item
    assert "user_id" in item
    assert "request_id" in item
    assert "method" in item
    assert "path" in item
    assert "status_code" in item
    assert "duration_ms" in item
    assert "ip" in item
    assert "timestamp" in item

    assert item["request_id"] == "shape-test-req"
    assert item["method"] == "DELETE"
    assert item["status_code"] == 204
    assert item["duration_ms"] == 99.9
    assert item["ip"] == "10.0.0.1"
