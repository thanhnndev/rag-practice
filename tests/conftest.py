"""Pytest fixtures for auth & RBAC tests."""
import os
import tempfile
from unittest.mock import MagicMock, patch

# Tests are hermetic: never export traces, never reach real services or APIs.
# These are set before any src import; values from .env do not override them.
for _name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST", "COHERE_API_KEY"):
    os.environ[_name] = ""
os.environ.update({
    "LOG_DIR": tempfile.mkdtemp(prefix="edurag-logs-"),
    "OPENAI_API_KEY": "sk-test-not-a-real-key",
    "DEEPSEEK_API_KEY": "sk-test-not-a-real-key",
    "DATABASE_URL": "sqlite://",
    "OPENAI_BASE_URL": "http://127.0.0.1:1/v1",
    "QDRANT_HOST": "http://127.0.0.1:1",
    "NEO4J_URI": "bolt://127.0.0.1:1",
    "REDIS_HOST": "127.0.0.1",
    "REDIS_PORT": "1",
})

patch.dict("sys.modules", {"aiosmtplib": MagicMock()}).start()

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pydantic_ai import models
from pydantic_ai.models.test import TestModel

import src.main
from src.agent.agent import LegalAgent
from src.core.auth import hash_password
from src.db.database import Base, get_db
from src.db.models import User
from src.main import app

# Fail loudly if any test would call a real model.
models.ALLOW_MODEL_REQUESTS = False
# The application database is replaced per test; skip the startup bootstrap.
src.main._try_init_db = lambda: None

# ---------------------------------------------------------------------------
# Save the original rate limiter before any test modifies it
# ---------------------------------------------------------------------------
_ORIGINAL_LIMITER = app.state.limiter


# ---------------------------------------------------------------------------
# Agent fixture: the chat flow runs the real LegalAgent on a fake model.
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_agent():
    """Patch ``create_agent`` so chat requests use a local fake model.

    Replace the model per test with
    ``mock_agent.create_agent.return_value = LegalAgent(model=FunctionModel(...))``.
    """
    default = LegalAgent(model=TestModel(call_tools=[], custom_output_text="Test answer"))
    with patch("src.agent.agent.create_agent", return_value=default) as create_agent:
        yield MagicMock(create_agent=create_agent)


# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="function")
def db_engine(tmp_path):
    """Create a fresh engine bound to a throwaway SQLite file per test."""
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'test_auth.db').as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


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
        hashed_password=hash_password("testpassword123"),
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
        hashed_password=hash_password("adminpassword123"),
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
