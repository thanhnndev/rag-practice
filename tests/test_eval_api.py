"""Unit tests for the evaluation API endpoints.

Covers:
- RBAC enforcement (non-admin rejected with 403)
- Graceful degradation when LANGFUSE_ENABLED=False
- Happy-path with mocked httpx
- Error paths: timeout, HTTP error, request error → 502
- Validation: empty experiment_name → 400
- Not configured → 503 for run/dataset-detail/experiment-detail
"""
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.core.auth import create_access_token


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


def _apply_langfuse_patches():
    """Return a list of patch objects for Langfuse config."""
    return [
        patch("src.api.eval_router.LANGFUSE_ENABLED", True),
        patch("src.api.eval_router.LANGFUSE_HOST", "https://langfuse.example.com"),
        patch("src.api.eval_router.LANGFUSE_PUBLIC_KEY", "pk-test-123"),
        patch("src.api.eval_router.LANGFUSE_SECRET_KEY", "sk-lf-secret-456"),
    ]


MOCK_DATASETS_LIST = {
    "data": [
        {
            "id": "ds-001",
            "name": "legal-qa",
            "description": "Legal QA benchmark dataset",
            "createdAt": "2024-01-15T10:00:00Z",
        },
    ],
    "meta": {"page": 1, "limit": 50, "totalItems": 1, "totalPages": 1},
}

@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    """Never touch the real data/eval state file."""
    monkeypatch.setattr("src.api.eval_router._STATE_FILE", tmp_path / "state.json")


MOCK_EXPERIMENTS = {
    "data": [{
        "id": "exp-001", "name": "baseline-v1 - 2024-01-15", "datasetId": "ds-001", "itemCount": 1,
        "startTime": "2024-01-15T10:00:00Z", "endTime": "2024-01-15T10:05:00Z",
    }],
    "meta": {},
}

MOCK_EXPERIMENT_ITEMS = {
    "data": [{
        "traceId": "trace-001", "input": '{"question": "Q1?"}', "output": '{"answer": "A1"}',
        "expectedOutput": '{"expected_answer": "A1"}',
        "scores": [{"name": "faithfulness", "value": 0.9}],
    }],
    "meta": {},
}


def _patched(*responses):
    client = _make_mock_client(get_side_effect=[
        MagicMock(status_code=200, json=MagicMock(return_value=r)) for r in responses
    ])
    return (patch("src.api.eval_router.LANGFUSE_ENABLED", True),
            patch("src.api.eval_router.httpx.AsyncClient", return_value=client))


# ---------------------------------------------------------------------------
# RBAC — non-admin rejected with 403
# ---------------------------------------------------------------------------

def test_eval_datasets_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on datasets endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/evaluations/datasets",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "admin" in resp.json()["detail"].lower()


def test_eval_experiments_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on experiments endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/evaluations/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_eval_run_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on run endpoint."""
    token = _user_jwt()
    resp = client.post(
        "/api/admin/evaluations/run",
        json={
            "dataset_name": "legal-qa",
            "experiment_name": "test-exp",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_eval_dataset_detail_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on dataset detail endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/evaluations/datasets/legal-qa",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_eval_experiment_detail_rejects_non_admin(client, test_user):
    """Non-admin users must get 403 on experiment detail endpoint."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/evaluations/exp-001",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Graceful degradation — Langfuse not configured
# ---------------------------------------------------------------------------

def test_eval_datasets_returns_empty_when_disabled(client, admin_user):
    """When LANGFUSE_ENABLED is False, datasets endpoint returns empty list."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.get(
            "/api/admin/evaluations/datasets",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


def test_eval_experiments_returns_empty_when_disabled(client, admin_user):
    """When LANGFUSE_ENABLED is False, experiments endpoint returns empty list."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.get(
            "/api/admin/evaluations/",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


def test_eval_run_returns_503_when_disabled(client, admin_user):
    """When LANGFUSE_ENABLED is False, run endpoint returns 503."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.post(
            "/api/admin/evaluations/run",
            json={
                "dataset_name": "legal-qa",
                "experiment_name": "test-exp",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"].lower()


def test_eval_dataset_detail_returns_503_when_disabled(client, admin_user):
    """When LANGFUSE_ENABLED is False, dataset detail returns 503."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.get(
            "/api/admin/evaluations/datasets/legal-qa",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 503


def test_eval_experiment_detail_returns_503_when_disabled(client, admin_user):
    """When LANGFUSE_ENABLED is False, experiment detail returns 503."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.get(
            "/api/admin/evaluations/exp-001",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 503


# ---------------------------------------------------------------------------
# Validation — POST /run with invalid input
# ---------------------------------------------------------------------------

def test_eval_run_empty_experiment_name(client, admin_user):
    """POST /run with empty experiment_name returns 400."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.post(
            "/api/admin/evaluations/run",
            json={
                "dataset_name": "legal-qa",
                "experiment_name": "",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 400
    assert "must not be empty" in resp.json()["detail"]


def test_eval_run_whitespace_experiment_name(client, admin_user):
    """POST /run with whitespace-only experiment_name returns 400."""
    token = _admin_jwt()
    with patch("src.api.eval_router.LANGFUSE_ENABLED", False):
        resp = client.post(
            "/api/admin/evaluations/run",
            json={
                "dataset_name": "legal-qa",
                "experiment_name": "   ",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Happy path — GET /datasets
# ---------------------------------------------------------------------------

def test_eval_datasets_success(client, admin_user):
    """Successful datasets list proxies to Langfuse and returns data."""
    mock_response = _make_mock_response(MOCK_DATASETS_LIST)
    mock_client = _make_mock_client(get_return_value=mock_response)

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/datasets",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "legal-qa"


# ---------------------------------------------------------------------------
# Happy path — GET / (experiments list)
# ---------------------------------------------------------------------------

def test_eval_experiments_success(client, admin_user):
    enabled, http = _patched(MOCK_DATASETS_LIST, {"meta": {"totalItems": 1}}, MOCK_EXPERIMENTS)
    with enabled, http:
        resp = client.get("/api/admin/evaluations/", headers={"Authorization": f"Bearer {_admin_jwt()}"})

    assert resp.status_code == 200
    item = resp.json()["items"][0]
    assert item["id"] == "exp-001"
    assert item["dataset_name"] == "legal-qa"


# ---------------------------------------------------------------------------
# Happy path — GET /datasets/{name}
# ---------------------------------------------------------------------------

def test_eval_dataset_detail_success(client, admin_user):
    enabled, http = _patched({
        "name": "legal-qa",
        "items": [{"id": "item-001", "input": {"question": "Q?"}, "expectedOutput": {"expected_answer": "A"}}],
    })
    with enabled, http:
        resp = client.get(
            "/api/admin/evaluations/datasets/legal-qa",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    assert resp.json()["items"][0]["id"] == "item-001"


# ---------------------------------------------------------------------------
# Happy path — GET /{experiment_id}
# ---------------------------------------------------------------------------

def test_eval_experiment_detail_success(client, admin_user):
    enabled, http = _patched(MOCK_EXPERIMENTS, MOCK_DATASETS_LIST, MOCK_EXPERIMENT_ITEMS)
    with enabled, http:
        resp = client.get(
            "/api/admin/evaluations/exp-001",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["dataset_name"] == "legal-qa"
    assert data["avg_score"] == 0.9
    assert data["item_scores"][0]["trace_id"] == "trace-001"
    assert data["item_scores"][0]["output"] == {"answer": "A1"}


# ---------------------------------------------------------------------------
# Happy path — POST /run
# ---------------------------------------------------------------------------

def test_eval_run_success(client, admin_user):
    """POST /run starts the experiment in the background."""
    with patch("src.api.eval_router.LANGFUSE_ENABLED", True), \
         patch("src.eval.ragas_experiment.run_ragas_experiment", return_value={"avg_scores": {}}):
        resp = client.post(
            "/api/admin/evaluations/run",
            json={"dataset_name": "legal-qa", "experiment_name": "test-exp"},
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.status_code == 200
    assert resp.json()["status"] == "started"


# ---------------------------------------------------------------------------
# Error paths — timeouts, HTTP errors, request errors
# ---------------------------------------------------------------------------

def test_eval_datasets_timeout(client, admin_user):
    """Timeout on datasets request returns 502."""
    mock_client = _make_mock_client(
        get_side_effect=httpx.TimeoutException("Connection timed out")
    )

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/datasets",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "timed out" in resp.json()["detail"].lower()


def test_eval_experiments_timeout(client, admin_user):
    """Timeout on experiments request returns 502."""
    mock_client = _make_mock_client(
        get_side_effect=httpx.TimeoutException("Connection timed out")
    )

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502


def test_eval_experiments_http_error(client, admin_user):
    """HTTP error on experiments request returns 502."""
    error_response = MagicMock()
    error_response.status_code = 401
    http_error = httpx.HTTPStatusError(
        "Unauthorized", request=MagicMock(), response=error_response
    )
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(side_effect=http_error)
    mock_client = _make_mock_client(get_return_value=mock_response)

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502


def test_eval_experiments_request_error(client, admin_user):
    """Connection refused on experiments request returns 502."""
    mock_client = _make_mock_client(
        get_side_effect=httpx.RequestError("Connection refused", request=MagicMock())
    )

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 502
    assert "unreachable" in resp.json()["detail"].lower()


def test_eval_datasets_not_found(client, admin_user):
    """404 from Langfuse on the dataset list means there are no datasets."""
    response = MagicMock()
    response.raise_for_status = MagicMock(side_effect=httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=MagicMock(status_code=404)
    ))
    with patch("src.api.eval_router.LANGFUSE_ENABLED", True), \
         patch("src.api.eval_router.httpx.AsyncClient", return_value=_make_mock_client(get_return_value=response)):
        resp = client.get(
            "/api/admin/evaluations/datasets",
            headers={"Authorization": f"Bearer {_admin_jwt()}"},
        )

    assert resp.json() == {"items": [], "total": 0}


def test_eval_experiment_detail_not_found(client, admin_user):
    """404 from Langfuse on experiment detail returns 404 to client."""
    error_response = MagicMock()
    error_response.status_code = 404
    http_error = httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=error_response
    )
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(side_effect=http_error)
    mock_client = _make_mock_client(get_return_value=mock_response)

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/nonexistent-exp",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Pagination validation
# ---------------------------------------------------------------------------

def test_eval_datasets_invalid_limit(client, admin_user):
    """Limit < 1 on datasets returns 422."""
    token = _admin_jwt()
    resp = client.get(
        "/api/admin/evaluations/datasets?limit=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_eval_datasets_limit_too_high(client, admin_user):
    """Limit > 200 on datasets returns 422."""
    token = _admin_jwt()
    resp = client.get(
        "/api/admin/evaluations/datasets?limit=201",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_eval_experiments_invalid_offset(client, admin_user):
    """Negative offset on experiments returns 422."""
    token = _admin_jwt()
    resp = client.get(
        "/api/admin/evaluations/?offset=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Redaction / security
# ---------------------------------------------------------------------------

def test_no_secret_key_in_eval_error_response(client, admin_user):
    """Error responses must never contain secret keys or tokens."""
    mock_client = _make_mock_client(
        get_side_effect=httpx.RequestError("Connection refused", request=MagicMock())
    )

    token = _admin_jwt()
    patches = _apply_langfuse_patches()
    patches.append(patch("src.api.eval_router.httpx.AsyncClient", return_value=mock_client))

    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        resp = client.get(
            "/api/admin/evaluations/",
            headers={"Authorization": f"Bearer {token}"},
        )

    body = resp.text
    assert "sk-lf" not in body
    assert "SECRET" not in body
    assert "secret-456" not in body
