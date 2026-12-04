"""Tests for the Langfuse tracing proxy endpoints.

Covers:
- RBAC enforcement (non-admin rejected)
- Graceful degradation when LANGFUSE_ENABLED is False
- Happy-path list and detail with mocked httpx
- Error paths: timeout, HTTP error, request error → 502
- Trace not found → 404
- Not configured → 503 for detail endpoint
- Pagination validation
- Redaction: no secret keys in error responses
"""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.core.auth import create_access_token
from src.db.models import User, UserRole


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _admin_jwt(email="admin@example.com"):
    """Generate JWT directly to avoid rate limiting from login calls."""
    return create_access_token(data={"sub": email, "role": "admin"})


def _user_jwt(email="testuser@example.com"):
    """Generate JWT for a non-admin user."""
    return create_access_token(data={"sub": email, "role": "user"})


def _make_mock_response(json_data):
    """Create a mock httpx response that won't raise on raise_for_status."""
    r = MagicMock()
    r.json.return_value = json_data
    r.raise_for_status = MagicMock()
    return r


def _make_mock_client(get_return_value=None, get_side_effect=None):
    """Create a mock httpx.AsyncClient that works as an async context manager."""
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    if get_side_effect is not None:
        mock_client.get = AsyncMock(side_effect=get_side_effect)
    else:
        mock_client.get = AsyncMock(return_value=get_return_value)
    return mock_client


@pytest.fixture
def admin_client(client, db_session):
    """Create admin user in client's DB and return the test client."""
    user = User(
        email="admin@example.com",
        hashed_password="dummy_hash",  # not used for JWT auth
        role=UserRole.admin,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    return client


# Mock Langfuse v2 observation rows
def _root(trace_id, latency, **extra):
    return {
        "id": f"root-{trace_id}", "traceId": trace_id, "traceName": "chat", "type": "CHAIN",
        "isRootObservation": True, "parentObservationId": None, "latency": latency,
        "startTime": "2024-01-15T10:00:00Z", "userId": "user-123", "tags": ["production"], **extra,
    }


def _generation(trace_id, model, cost):
    return {
        "id": f"gen-{trace_id}", "traceId": trace_id, "type": "GENERATION", "model": model,
        "totalCost": cost, "parentObservationId": f"root-{trace_id}",
        "startTime": "2024-01-15T10:00:01Z", "inputUsage": 100, "outputUsage": 50,
    }


# ---------------------------------------------------------------------------
# RBAC tests
# ---------------------------------------------------------------------------

def test_langfuse_traces_list_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on the Langfuse traces list endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/langfuse-traces",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


def test_langfuse_traces_detail_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on the Langfuse trace detail endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/langfuse-traces/trace-001",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Graceful degradation — Langfuse not configured
# ---------------------------------------------------------------------------

def test_langfuse_traces_list_returns_empty_when_disabled(admin_client):
    """When LANGFUSE_ENABLED is False, list endpoint returns empty list."""
    with patch("src.api.admin_router.LANGFUSE_ENABLED", False):
        token = _admin_jwt()
        resp = admin_client.get(
            "/api/admin/langfuse-traces",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["entries"] == []
    assert data["total"] == 0


def test_langfuse_traces_detail_returns_503_when_disabled(admin_client):
    """When LANGFUSE_ENABLED is False, detail endpoint returns 503."""
    with patch("src.api.admin_router.LANGFUSE_ENABLED", False):
        token = _admin_jwt()
        resp = admin_client.get(
            "/api/admin/langfuse-traces/trace-001",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Happy path — mocked httpx calls
# ---------------------------------------------------------------------------

def test_langfuse_traces_list_success(admin_client):
    """Root observations become trace rows; generations supply model and cost."""
    mock_client = _make_mock_client(get_side_effect=[
        _make_mock_response({"data": [_root("trace-001", 1.234), _root("trace-002", 2.0)], "meta": {}}),
        _make_mock_response({"data": [_generation("trace-001", "deepseek-flash", 0.0042)], "meta": {}}),
    ])

    with patch("src.api.admin_router.LANGFUSE_ENABLED", True), \
         patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client):
        resp = admin_client.get(
            "/api/admin/langfuse-traces?limit=50&offset=0",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    entry = data["entries"][0]
    assert entry["id"] == "trace-001"
    assert entry["name"] == "chat"
    assert entry["latency_ms"] == 1234
    assert entry["total_cost"] == 0.0042
    assert entry["model"] == "deepseek-flash"
    assert data["entries"][1]["model"] is None


def test_langfuse_traces_detail_success(admin_client):
    rows = [
        _root("trace-001", 1.234, input='{"query": "What is Article 12?"}', output="Article 12 states..."),
        _generation("trace-001", "deepseek-flash", 0.0042),
    ]
    mock_client = _make_mock_client(get_return_value=_make_mock_response({"data": rows, "meta": {}}))

    with patch("src.api.admin_router.LANGFUSE_ENABLED", True), \
         patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client):
        headers = {"Authorization": f"Bearer {_admin_jwt()}"}
        resp = admin_client.get("/api/admin/langfuse-traces/trace-001", headers=headers)
        spans = admin_client.get("/api/admin/langfuse-traces/trace-001/observations", headers=headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["model"] == "deepseek-flash"
    assert data["latency_ms"] == 1234
    assert data["input"] == {"query": "What is Article 12?"}
    assert data["output"] == "Article 12 states..."
    assert spans.json()["total"] == 2
    assert spans.json()["observations"][1]["usage"] == {"input": 100, "output": 50, "total": 150}


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

def test_langfuse_traces_list_timeout(admin_client):
    """Timeout on list request returns 502."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.TimeoutException("Connection timed out"))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "timed out" in resp.json()["detail"].lower()


def test_langfuse_traces_list_http_error(admin_client):
    """HTTP error on list request returns 502."""
    import httpx
    error_response = MagicMock()
    error_response.status_code = 401
    http_error = httpx.HTTPStatusError(
        "Unauthorized", request=MagicMock(), response=error_response
    )
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(side_effect=http_error)
    mock_client = _make_mock_client(get_return_value=mock_response)

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "api error" in resp.json()["detail"].lower()


def test_langfuse_traces_list_request_error(admin_client):
    """Connection refused on list request returns 502 with 'unreachable'."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.RequestError("Connection refused", request=MagicMock()))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "unreachable" in resp.json()["detail"].lower()


def test_langfuse_traces_detail_not_found(admin_client):
    """404 from Langfuse on detail returns 404 to client."""
    import httpx
    error_response = MagicMock()
    error_response.status_code = 404
    http_error = httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=error_response
    )
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(side_effect=http_error)
    mock_client = _make_mock_client(get_return_value=mock_response)

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces/nonexistent-trace",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_langfuse_traces_detail_timeout(admin_client):
    """Timeout on detail request returns 502."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.TimeoutException("Connection timed out"))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces/trace-001",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502


# ---------------------------------------------------------------------------
# Pagination validation
# ---------------------------------------------------------------------------

def test_langfuse_traces_list_invalid_limit(admin_client):
    """Limit < 1 returns 422."""
    token = _admin_jwt()
    resp = admin_client.get(
        "/api/admin/langfuse-traces?limit=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_langfuse_traces_list_limit_too_high(admin_client):
    """Limit > 200 returns 422."""
    token = _admin_jwt()
    resp = admin_client.get(
        "/api/admin/langfuse-traces?limit=201",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_langfuse_traces_list_negative_offset(admin_client):
    """Negative offset returns 422."""
    token = _admin_jwt()
    resp = admin_client.get(
        "/api/admin/langfuse-traces?offset=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Redaction / security
# ---------------------------------------------------------------------------

def test_no_secret_key_in_error_response(admin_client):
    """Error responses must never contain secret keys or tokens."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.RequestError("Connection refused", request=MagicMock()))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-traces",
            headers={"Authorization": f"Bearer {token}"},
        )

    body = resp.text
    assert "sk-lf" not in body
    assert "SECRET" not in body
    assert "secret-456" not in body


# ---------------------------------------------------------------------------
# Langfuse Metrics — RBAC
# ---------------------------------------------------------------------------

def test_langfuse_metrics_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on the Langfuse metrics endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/langfuse-metrics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Langfuse Metrics — Graceful degradation
# ---------------------------------------------------------------------------

def test_langfuse_metrics_returns_empty_when_disabled(admin_client):
    """When LANGFUSE_ENABLED is False, metrics endpoint returns zeroed response."""
    with patch("src.api.admin_router.LANGFUSE_ENABLED", False):
        token = _admin_jwt()
        resp = admin_client.get(
            "/api/admin/langfuse-metrics",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_traces"] == 0
    assert data["total_cost"] is None
    assert data["total_input_tokens"] == 0
    assert data["total_output_tokens"] == 0
    assert data["total_tokens"] == 0
    assert data["daily"] == []
    assert data["by_model"] == []
    assert data["window"] == "7d"


# ---------------------------------------------------------------------------
# Langfuse Metrics — Happy path
# ---------------------------------------------------------------------------

def test_langfuse_metrics_success(admin_client):
    volume = [{"time_dimension": "2024-01-15", "count_count": "6", "uniq_traceId": "2"}]
    usage = [
        {"time_dimension": "2024-01-15", "providedModelName": "deepseek-flash",
         "sum_inputTokens": "100", "sum_outputTokens": 50, "sum_totalCost": 0.5},
        {"time_dimension": "2024-01-14", "providedModelName": None,
         "sum_inputTokens": None, "sum_outputTokens": None, "sum_totalCost": None},
    ]
    mock_client = _make_mock_client(get_side_effect=[
        _make_mock_response({"data": volume}), _make_mock_response({"data": usage}),
    ])

    with patch("src.api.admin_router.LANGFUSE_ENABLED", True), \
         patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client):
        resp = admin_client.get(
            "/api/admin/langfuse-metrics?window=7d",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_traces"] == 2
    assert data["total_tokens"] == 150
    assert data["total_cost"] == 0.5
    assert [d["date"] for d in data["daily"]] == ["2024-01-15"]
    assert data["by_model"][0]["model"] == "deepseek-flash"


# ---------------------------------------------------------------------------
# Langfuse Metrics — Error handling
# ---------------------------------------------------------------------------

def test_langfuse_metrics_timeout(admin_client):
    """Timeout on metrics request returns 502."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.TimeoutException("Connection timed out"))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-metrics",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "timed out" in resp.json()["detail"].lower()


def test_langfuse_metrics_http_error(admin_client):
    """HTTP error on metrics request returns 502."""
    import httpx
    error_response = MagicMock()
    error_response.status_code = 401
    http_error = httpx.HTTPStatusError(
        "Unauthorized", request=MagicMock(), response=error_response
    )
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(side_effect=http_error)
    mock_client = _make_mock_client(get_return_value=mock_response)

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-metrics",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "api error" in resp.json()["detail"].lower()


def test_langfuse_metrics_request_error(admin_client):
    """Connection refused on metrics request returns 502 with 'unreachable'."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.RequestError("Connection refused", request=MagicMock()))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2]:
        resp = admin_client.get(
            "/api/admin/langfuse-metrics",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "unreachable" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Langfuse Metrics — Window validation
# ---------------------------------------------------------------------------

def test_langfuse_metrics_invalid_window(admin_client):
    """Invalid window value returns 422."""
    token = _admin_jwt()
    resp = admin_client.get(
        "/api/admin/langfuse-metrics?window=1d",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422
    assert "7d" in resp.json()["detail"]


def test_langfuse_metrics_window_30d(admin_client):
    mock_client = _make_mock_client(get_return_value=_make_mock_response({"data": []}))

    with patch("src.api.admin_router.LANGFUSE_ENABLED", True), \
         patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client):
        resp = admin_client.get(
            "/api/admin/langfuse-metrics?window=30d",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    assert resp.json()["window"] == "30d"


# ---------------------------------------------------------------------------
# Langfuse Metrics — Redaction / security
# ---------------------------------------------------------------------------

def test_no_secret_key_in_metrics_error_response(admin_client):
    """Metrics error responses must never contain secret keys or tokens."""
    import httpx
    mock_client = _make_mock_client(get_side_effect=httpx.RequestError("Connection refused", request=MagicMock()))

    patches = [
        patch("src.api.admin_router.LANGFUSE_ENABLED", True),
        patch("src.api.admin_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.admin_router.LANGFUSE_PUBLIC_KEY", "pk-test-123"),
        patch("src.api.admin_router.LANGFUSE_SECRET_KEY", "sk-lf-secret-456"),
        patch("src.api.admin_router.httpx.AsyncClient", return_value=mock_client),
    ]

    token = _admin_jwt()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        resp = admin_client.get(
            "/api/admin/langfuse-metrics",
            headers={"Authorization": f"Bearer {token}"},
        )

    body = resp.text
    assert "sk-lf" not in body
    assert "SECRET" not in body
    assert "secret-456" not in body
