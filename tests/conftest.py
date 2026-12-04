"""Pytest fixtures for auth & RBAC tests."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Mock heavy dependencies at module level BEFORE any src imports.
# Import chain: src.main → src.api.chat_router → src.streaming → src.tools
#   → src.search.engine → Embedder → sentence_transformers + torch
#   → src.services.vector_store → qdrant_client
# Without this, importing src.main fails with ModuleNotFoundError.
# Per Python docs: patch.dict('sys.modules', ...) for mocking imports.
# ---------------------------------------------------------------------------
_mock_st = MagicMock()
_mock_st.SentenceTransformer = MagicMock
_mock_torch = MagicMock()
_mock_torch.cuda.is_available = MagicMock(return_value=False)
# qdrant_client mock: vector_store imports qdrant_client.QdrantClient and
# qdrant_client.http.models.{Distance, VectorParams, PointStruct}
_mock_qdrant = MagicMock()
_mock_qdrant.QdrantClient = MagicMock
_mock_qdrant_http_models = MagicMock()
_mock_qdrant_http = MagicMock()
_mock_qdrant_http.models = _mock_qdrant_http_models
_mock_qdrant_http_models.Distance = MagicMock
_mock_qdrant_http_models.VectorParams = MagicMock
_mock_qdrant_http_models.PointStruct = MagicMock
# Mock shellingham (used by typer._completion_shared)
_mock_shellingham = MagicMock()
patch.dict("sys.modules", {
    "sentence_transformers": _mock_st,
    "torch": _mock_torch,
    "qdrant_client": _mock_qdrant,
    "qdrant_client.http": _mock_qdrant,
    "qdrant_client.http.models": _mock_qdrant_http_models,
    "shellingham": _mock_shellingham,
}).start()

# ---------------------------------------------------------------------------
# Mock src.agent at module level — same pattern as above.
# src.agent is lazy-imported inside chat_router function bodies.
# We mock it permanently for all tests so there are no import-order issues.
# ---------------------------------------------------------------------------
_mock_agent = MagicMock()
_mock_agent.create_agent = MagicMock()
_mock_agent.run_agent_loop = MagicMock()
patch.dict("sys.modules", {
    "src.agent.agent": _mock_agent,
    "aiosmtplib": MagicMock(),
}).start()

# ---------------------------------------------------------------------------
# Patch Path.mkdir to gracefully handle /app directory creation in tests.
# The eval_router hardcodes _STATE_DIR = Path("/app/data/eval") which
# fails with PermissionError on non-Docker hosts.
# ---------------------------------------------------------------------------
_original_mkdir = Path.mkdir

def _safe_mkdir(self, mode=0o777, parents=False, exist_ok=False):
    """Mkdir that silently succeeds for /app paths in test environments."""
    path_str = str(self)
    if path_str.startswith("/app"):
        try:
            _original_mkdir(self, mode=mode, parents=parents, exist_ok=exist_ok)
        except (PermissionError, OSError):
            pass  # Skip in test environments without /app write access
    else:
        _original_mkdir(self, mode=mode, parents=parents, exist_ok=exist_ok)

Path.mkdir = _safe_mkdir

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.db.database import Base, get_db
from src.main import app
from src.db.models import User

# ---------------------------------------------------------------------------
# Save the original rate limiter before any test modifies it
# ---------------------------------------------------------------------------
_ORIGINAL_LIMITER = app.state.limiter


# ---------------------------------------------------------------------------
# Fixture providing access to the module-level mock src.agent.
# Tests can configure mock_agent.create_agent.return_value per test.
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_agent():
    """Return the module-level mock src.agent module.

    Configure per-test by setting mock_agent.create_agent.return_value.
    Call counts are reset between tests but return_value is preserved.
    """
    m = sys.modules["src.agent.agent"]
    m.create_agent.reset_mock(return_value=False)
    m.run_agent_loop.reset_mock(return_value=False)
    return m

# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------

TEST_DB_PATH = Path(__file__).parent / "test_auth.db"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@pytest.fixture(scope="function")
def db_engine():
    """Create a fresh engine bound to an in-memory-equivalent SQLite DB per test."""
    engine = create_engine(
        "sqlite:///./test_auth.db",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    # Clean up the on-disk test DB file
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink(missing_ok=True)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Yield a SQLAlchemy Session bound to the test engine."""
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
    """Create a TestClient with get_db overridden to use the test engine."""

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
    # Restore the original rate limiter in case another test modified it
    app.state.limiter = _ORIGINAL_LIMITER


# ---------------------------------------------------------------------------
# User fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def test_user(client, db_session):
    """Create a regular user via direct DB (registration endpoint added in T02).

    Once the POST /auth/register endpoint exists, this fixture should be
    updated to call it via the API instead of inserting directly.
    """
    user = User(
        email="testuser@example.com",
        hashed_password=pwd_context.hash("testpassword123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }


@pytest.fixture
def admin_user(db_session):
    """Create an admin-role user directly in the DB."""
    user = User(
        email="admin@example.com",
        hashed_password=pwd_context.hash("adminpassword123"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }
