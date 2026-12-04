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
# Module-level fixtures shared across test classes
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_tools():
    """Mock src.tools module to avoid GOOGLE_API_KEY / JINA_API_KEY requirement."""
    import sys

    mock_tools_dict = {
        "search_legal_knowledge": {
            "fn": lambda query: f"Results for: {query}",
            "description": "Search for official Vietnamese legal articles, clauses, and regulations in the database. Essential for any legal question.",
            "parameters": {"query": "string"},
        },
        "calculate": {
            "fn": lambda expression: "42",
            "description": "Evaluate simple math expressions for legal fee calculations or date differences.",
            "parameters": {"expression": "string"},
        },
        "fetch_url": {
            "fn": lambda url: f"Content from {url}",
            "description": "Fetch content from a specific URL if the user provides a direct link to a law or document.",
            "parameters": {"url": "string"},
        },
    }

    def mock_get_tool_schemas():
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool["description"],
                    "parameters": {
                        "type": "object",
                        "properties": {
                            k: {"type": v, "description": k}
                            for k, v in tool["parameters"].items()
                        },
                        "required": list(tool["parameters"].keys()),
                    },
                },
            }
            for name, tool in mock_tools_dict.items()
        ]

    mock_module = type(sys)("src.tools")
    mock_module.TOOLS = mock_tools_dict
    mock_module.get_tool_schemas = mock_get_tool_schemas
    sys.modules["src.tools"] = mock_module
    yield mock_tools_dict
    del sys.modules["src.tools"]


@pytest.fixture
def mock_agent_loop():
    """Mock src.agent to avoid DASHSCOPE_API_KEY requirement."""
    import sys

    mock_agent = type(sys)("src.agent")

    def mock_create_agent():
        return None

    def mock_run_agent_loop(client, user_input, max_turns=10):
        return f"Mock response to: {user_input}"

    mock_agent.create_agent = mock_create_agent
    mock_agent.run_agent_loop = mock_run_agent_loop
    sys.modules["src.agent"] = mock_agent
    yield mock_agent
    del sys.modules["src.agent"]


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


class TestToolsEndpoints:
    """Tests for /api/tools and /api/tools/{name}/schema endpoints."""

    def test_list_tools_returns_200(self, client_no_db, mock_tools):
        """GET /api/tools returns 200 with tools array."""
        resp = client_no_db.get("/api/tools")
        assert resp.status_code == 200
        body = resp.json()
        assert "tools" in body
        assert isinstance(body["tools"], list)

    def test_list_tools_returns_3_tools(self, client_no_db, mock_tools):
        """GET /api/tools returns exactly 3 tools."""
        resp = client_no_db.get("/api/tools")
        body = resp.json()
        assert len(body["tools"]) == 3

    def test_list_tools_has_expected_names(self, client_no_db, mock_tools):
        """GET /api/tools returns search_legal_knowledge, calculate, fetch_url."""
        resp = client_no_db.get("/api/tools")
        body = resp.json()
        names = {t["name"] for t in body["tools"]}
        assert names == {"search_legal_knowledge", "calculate", "fetch_url"}

    def test_list_tools_has_description_and_parameters(self, client_no_db, mock_tools):
        """Each tool in the listing has name, description, and parameters."""
        resp = client_no_db.get("/api/tools")
        body = resp.json()
        for tool in body["tools"]:
            assert "name" in tool
            assert "description" in tool
            assert "parameters" in tool
            assert len(tool["description"]) > 0
            assert isinstance(tool["parameters"], dict)

    def test_tool_schema_returns_openai_format(self, client_no_db, mock_tools):
        """GET /api/tools/calculate/schema returns OpenAI function-calling format."""
        resp = client_no_db.get("/api/tools/calculate/schema")
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "function"
        assert "function" in body
        fn = body["function"]
        assert fn["name"] == "calculate"
        assert "description" in fn
        assert "parameters" in fn
        assert fn["parameters"]["type"] == "object"
        assert "properties" in fn["parameters"]
        assert "required" in fn["parameters"]

    def test_tool_schema_search_legal(self, client_no_db, mock_tools):
        """GET /api/tools/search_legal_knowledge/schema returns correct schema."""
        resp = client_no_db.get("/api/tools/search_legal_knowledge/schema")
        assert resp.status_code == 200
        body = resp.json()
        assert body["function"]["name"] == "search_legal_knowledge"
        assert "query" in body["function"]["parameters"]["properties"]

    def test_tool_schema_fetch_url(self, client_no_db, mock_tools):
        """GET /api/tools/fetch_url/schema returns correct schema."""
        resp = client_no_db.get("/api/tools/fetch_url/schema")
        assert resp.status_code == 200
        body = resp.json()
        assert body["function"]["name"] == "fetch_url"
        assert "url" in body["function"]["parameters"]["properties"]

    def test_tool_schema_404_for_nonexistent(self, client_no_db, mock_tools):
        """GET /api/tools/nonexistent/schema returns 404."""
        resp = client_no_db.get("/api/tools/nonexistent/schema")
        assert resp.status_code == 404
        body = resp.json()
        assert "detail" in body
        assert "nonexistent" in body["detail"]

    def test_tools_no_auth_required(self, client_no_db, mock_tools):
        """GET /api/tools works without authentication."""
        resp = client_no_db.get("/api/tools", headers={})
        assert resp.status_code == 200


class TestCompatEndpoint:
    """Tests for backwards-compatible POST /chat endpoint."""

    def test_compat_post_returns_response(self, client_no_db, mock_agent_loop):
        """POST /chat with valid query returns 200 with response and X-Deprecated header."""
        resp = client_no_db.post("/chat", json={"query": "What is the law?"})
        assert resp.status_code == 200
        body = resp.json()
        assert "response" in body
        assert "Mock response to:" in body["response"]

    def test_compat_x_deprecated_header_present(self, client_no_db, mock_agent_loop):
        """POST /chat includes X-Deprecated header directing clients to migrate."""
        resp = client_no_db.post("/chat", json={"query": "Hello"})
        assert resp.headers.get("X-Deprecated") == "Use /api/chat or /api/chat/stream instead"

    def test_compat_empty_query_returns_422(self, client_no_db):
        """POST /chat with empty query returns 422 validation error."""
        resp = client_no_db.post("/chat", json={"query": ""})
        assert resp.status_code == 422

    def test_compat_missing_query_returns_422(self, client_no_db):
        """POST /chat with missing query field returns 422 validation error."""
        resp = client_no_db.post("/chat", json={})
        assert resp.status_code == 422

    def test_compat_no_api_key_returns_502(self, client_no_db):
        """POST /chat without DASHSCOPE_API_KEY returns 502 with correct detail."""
        with patch("src.api.compat_router.DASHSCOPE_API_KEY", ""):
            resp = client_no_db.post("/chat", json={"query": "Hello"})
            assert resp.status_code == 502
            body = resp.json()
            assert body["detail"] == "AI service unavailable: DASHSCOPE_API_KEY not configured"

    def test_compat_no_api_key_still_has_deprecated_header(self, client_no_db):
        """POST /chat returning 502 still includes X-Deprecated header."""
        with patch("src.api.compat_router.DASHSCOPE_API_KEY", ""):
            resp = client_no_db.post("/chat", json={"query": "Hello"})
            assert resp.headers.get("X-Deprecated") == "Use /api/chat or /api/chat/stream instead"

    def test_compat_no_auth_required(self, client_no_db, mock_agent_loop):
        """POST /chat works without authentication."""
        resp = client_no_db.post("/chat", json={"query": "Test"}, headers={})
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


class TestFullFlow:
    """Sequential integration flow: health → tools → compat."""

    def test_health_to_tools_to_compat_flow(self, client_no_db, mock_tools, mock_agent_loop):
        """Sequential flow: health OK → list tools → POST /chat returns mocked response."""
        # Step 1: Health check passes
        resp = client_no_db.get("/health")
        assert resp.status_code == 200
        health_body = resp.json()
        assert health_body["status"] in ("ok", "degraded")
        assert "version" in health_body

        # Step 2: List tools succeeds
        resp = client_no_db.get("/api/tools")
        assert resp.status_code == 200
        tools_body = resp.json()
        assert len(tools_body["tools"]) == 3

        # Step 3: Compat chat returns mocked response
        resp = client_no_db.post("/chat", json={"query": "Legal question about contracts"})
        assert resp.status_code == 200
        compat_body = resp.json()
        assert "response" in compat_body
        assert "Mock response to:" in compat_body["response"]
        assert resp.headers.get("X-Deprecated") == "Use /api/chat or /api/chat/stream instead"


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

    def test_tools_endpoint_not_shadowed(self, client_no_db, mock_tools):
        """GET /api/tools returns tools JSON, not index.html."""
        resp = client_no_db.get("/api/tools")
        assert resp.status_code == 200
        assert "application/json" in resp.headers.get("content-type", "")
        body = resp.json()
        assert "tools" in body

    def test_spa_still_served(self, client_no_db):
        """GET / returns index.html content from SPA fallback."""
        resp = client_no_db.get("/")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/html" in content_type
        assert "<html" in resp.text.lower() or "<!doctype" in resp.text.lower()

    def test_unknown_path_serves_spa(self, client_no_db):
        """GET /dashboard returns index.html (SPA history-mode fallback)."""
        resp = client_no_db.get("/dashboard")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/html" in content_type
