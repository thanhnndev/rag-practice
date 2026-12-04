"""Integration tests for health, readiness, liveness, and tools endpoints."""
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.main import app
from src.db.database import get_db
from src.api.health_router import HealthCheck


@pytest.fixture
def client_no_db():
    """TestClient with DB dependency overridden to a no-op for unauthenticated probes.

    Resets the rate-limiter storage to prevent cross-test pollution from
    accumulated rate-limit counters (SlowAPIMiddleware captures the Limiter
    at __init__ time, so replacing app.state.limiter is ineffective).
    """
    # Clear rate limit storage to avoid accumulated counters from prior tests
    try:
        app.state.limiter.reset()
    except Exception:
        # Fallback: clear the storage keys directly
        try:
            app.state.limiter._storage.storage.clear()
        except Exception:
            pass

    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

class TestHealthEndpoints:
    """Tests for /health, /ready, and /live endpoints."""

    def test_health_returns_200(self, client_no_db):
        """GET /health returns 200 with status and checks."""
        resp = client_no_db.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert "status" in body
        assert "checks" in body
        assert "version" in body
        assert body["version"] == "0.1.0"

    def test_health_has_database_check(self, client_no_db):
        """GET /health includes a database check."""
        resp = client_no_db.get("/health")
        body = resp.json()
        assert "database" in body["checks"]
        assert body["checks"]["database"]["status"] in ("up", "down")

    def test_health_content_type(self, client_no_db):
        """GET /health returns application/json."""
        resp = client_no_db.get("/health")
        assert "application/json" in resp.headers.get("content-type", "")

    def test_ready_returns_200(self, client_no_db):
        """GET /ready returns 200 with structured status."""
        resp = client_no_db.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert "status" in body
        assert body["status"] in ("ok", "degraded", "down")
        assert "checks" in body

    def test_ready_has_all_probes(self, client_no_db):
        """GET /ready includes database, qdrant, embedding, and llm checks."""
        resp = client_no_db.get("/ready")
        body = resp.json()
        checks = body["checks"]
        assert "database" in checks
        assert "qdrant" in checks
        assert "embedding_model" in checks
        assert "llm" in checks

    def test_ready_llm_is_unknown(self, client_no_db):
        """GET /ready reports LLM as unknown (no ping endpoint)."""
        resp = client_no_db.get("/ready")
        body = resp.json()
        llm = body["checks"]["llm"]
        assert llm["status"] == "unknown"

    def test_ready_qdrant_unknown_when_host_not_set(self, client_no_db):
        """GET /ready reports qdrant as unknown when QDRANT_HOST is empty."""
        with patch("src.api.health_router.QDRANT_BASE_URL", ""):
            resp = client_no_db.get("/ready")
            body = resp.json()
            qdrant = body["checks"]["qdrant"]
            assert qdrant["status"] == "unknown"
            assert "QDRANT_HOST not configured" in qdrant["detail"]

    def test_ready_degraded_when_qdrant_unknown(self, client_no_db):
        """GET /ready returns degraded status when qdrant is unknown."""
        from src.api.health_router import _probe_database
        up_db = HealthCheck(status="up")
        with patch("src.api.health_router.QDRANT_BASE_URL", ""):
            with patch("src.api.health_router._probe_database", return_value=up_db):
                resp = client_no_db.get("/ready")
                body = resp.json()
                # LLM is also unknown, so overall should be degraded
                assert body["status"] == "degraded"

    def test_ready_embedding_degraded_when_preload_disabled(self, client_no_db):
        """GET /ready reports embedding as degraded when preload is disabled."""
        with patch("src.api.health_router.PRELOAD_MODELS", False):
            resp = client_no_db.get("/ready")
            body = resp.json()
            embedding = body["checks"]["embedding_model"]
            assert embedding["status"] == "degraded"
            assert "disabled" in embedding["detail"]

    def test_ready_embedding_up_when_model_ready(self, client_no_db):
        """GET /ready reports embedding as up after startup preload succeeds."""
        client_no_db.app.state.model_ready = True
        client_no_db.app.state.model_detail = "test-model on cpu"
        with patch("src.api.health_router.PRELOAD_MODELS", True):
            resp = client_no_db.get("/ready")
            body = resp.json()
            embedding = body["checks"]["embedding_model"]
            assert embedding["status"] == "up"
            assert embedding["detail"] == "test-model on cpu"

    def test_live_returns_200(self, client_no_db):
        """GET /live returns 200 with status ok."""
        resp = client_no_db.get("/live")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"

    def test_live_no_extra_fields(self, client_no_db):
        """GET /live returns minimal response."""
        resp = client_no_db.get("/live")
        body = resp.json()
        assert set(body.keys()) == {"status"}

    def test_health_no_auth_required(self, client_no_db):
        """GET /health works without authentication."""
        resp = client_no_db.get("/health", headers={})
        assert resp.status_code == 200

    def test_ready_no_auth_required(self, client_no_db):
        """GET /ready works without authentication."""
        resp = client_no_db.get("/ready", headers={})
        assert resp.status_code == 200

    def test_live_no_auth_required(self, client_no_db):
        """GET /live works without authentication."""
        resp = client_no_db.get("/live", headers={})
        assert resp.status_code == 200


class TestHealthNotRateLimited:
    """Verify health endpoints are never rate-limited, even under burst."""

    def test_health_not_rate_limited(self, client_no_db):
        """Call /health 25+ times — must never return 429."""
        for _ in range(25):
            resp = client_no_db.get("/health")
            assert resp.status_code != 429, "Health endpoint must never be rate-limited"
            assert resp.status_code == 200

    def test_live_not_rate_limited(self, client_no_db):
        """Call /live 25+ times — must never return 429."""
        for _ in range(25):
            resp = client_no_db.get("/live")
            assert resp.status_code != 429, "Liveness endpoint must never be rate-limited"
            assert resp.status_code == 200

    def test_ready_not_rate_limited(self, client_no_db):
        """Call /ready 25+ times — must never return 429."""
        for _ in range(25):
            resp = client_no_db.get("/ready")
            assert resp.status_code != 429, "Readiness endpoint must never be rate-limited"
            assert resp.status_code == 200


class TestSPANotShadowed:
    """Verify SPA catch-all does not shadow API routes."""

    def test_health_endpoint_not_shadowed(self, client_no_db):
        """GET /health returns health JSON, not index.html."""
        resp = client_no_db.get("/health")
        assert resp.status_code == 200
        assert "application/json" in resp.headers.get("content-type", "")
        body = resp.json()
        assert "status" in body
        assert "version" in body

    def test_ready_endpoint_not_shadowed(self, client_no_db):
        """GET /ready returns readiness JSON, not index.html."""
        resp = client_no_db.get("/ready")
        assert resp.status_code == 200
        assert "application/json" in resp.headers.get("content-type", "")
        body = resp.json()
        assert "status" in body
        assert "checks" in body

    def test_tools_endpoint_not_shadowed(self, client_no_db):
        """GET /api/tools returns tools JSON, not index.html."""
        resp = client_no_db.get("/api/tools")
        assert resp.status_code == 200
        assert "application/json" in resp.headers.get("content-type", "")
        body = resp.json()
        assert "tools" in body


class TestToolsEndpoints:
    def test_list_tools(self, client_no_db):
        resp = client_no_db.get("/api/tools")
        assert resp.status_code == 200
        assert "search_legal_knowledge" in resp.text

    def test_tool_schema(self, client_no_db):
        resp = client_no_db.get("/api/tools/search_legal_knowledge/schema")
        assert resp.status_code == 200
        assert "query" in resp.text

    def test_unknown_tool_schema_404(self, client_no_db):
        assert client_no_db.get("/api/tools/nope/schema").status_code == 404

    def test_compat_chat_removed(self, client_no_db):
        assert client_no_db.post("/chat", json={"query": "x"}).status_code in (404, 405)
