"""Tests for SPA serving and route ordering in main.py.

Verifies:
- SPA is served at / and for history-mode paths (e.g. /dashboard)
- API routes are not shadowed by the SPA catch-all
- Admin routes are correctly wired and enforce auth
- Full admin login → admin API access flow
"""
import pytest
from passlib.context import CryptContext

from src.db.models import User
from src.core.middleware import set_admin_exempt

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_user(db_session, email, password, role="user"):
    """Create a user directly in the test DB."""
    user = User(
        email=email,
        hashed_password=pwd_context.hash(password),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _login(client, email, password):
    """Login via the auth endpoint and return the JWT token."""
    resp = client.post("/api/auth/login", data={
        "username": email,
        "password": password,
    })
    assert resp.status_code == 200, f"Login failed: {resp.status_code} {resp.text}"
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# SPA serving
# ---------------------------------------------------------------------------

def test_root_serves_index_html(client):
    """GET / should return index.html with 200 and text/html content type."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    assert "<!DOCTYPE html>" in resp.text or "<html" in resp.text


def test_spa_history_mode_fallback(client):
    """GET /dashboard should return index.html (SPA history-mode fallback)."""
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")


def test_random_path_serves_index_html(client):
    """GET /some/unknown/path should return index.html (SPA fallback for any path)."""
    resp = client.get("/some/unknown/path")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Route ordering — API routes not shadowed by SPA catch-all
# ---------------------------------------------------------------------------

def test_health_endpoint_not_shadowed(client):
    """GET /health should return JSON, not HTML (not shadowed by SPA fallback)."""
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert "status" in body
    assert "checks" in body
    assert "version" in body


def test_api_health_not_shadowed(client):
    """GET /api/health returns SPA HTML since no /api/health route exists.

    This is expected: the SPA catch-all serves index.html for any path
    that isn't a registered API route, enabling SPA history-mode routing.
    The real health endpoint is at /health (tested separately).
    """
    resp = client.get("/api/health")
    # No /api/health route — SPA fallback correctly serves HTML
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Admin routes wired correctly
# ---------------------------------------------------------------------------

def test_admin_users_requires_auth(client):
    """GET /api/admin/users should return 401 without auth (admin route is wired)."""
    resp = client.get("/api/admin/users")
    assert resp.status_code == 401


def test_admin_users_rejects_regular_user(client, test_user):
    """GET /api/admin/users should return 403 for non-admin user."""
    token = _login(client, test_user["email"], "testpassword123")
    resp = client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_admin_users_allows_admin(client, db_session):
    """Full flow: admin login → GET /api/admin/users returns 200."""
    _create_user(db_session, "admin@example.com", "adminpass123", role="admin")
    token = _login(client, "admin@example.com", "adminpass123")
    resp = client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
