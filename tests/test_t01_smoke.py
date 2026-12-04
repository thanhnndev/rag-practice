"""Smoke tests for T01: verify fixtures and config work end-to-end."""
from src.core.config import JWT_SECRET_KEY, JWT_ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES


def test_jwt_config_values():
    assert JWT_ALGORITHM == "HS256"
    assert ACCESS_TOKEN_EXPIRE_MINUTES == 30
    assert len(JWT_SECRET_KEY) >= 32


def test_db_session_creates_user(db_session):
    """Verify db_session fixture yields a working session."""
    from src.db.models import User

    user = User(
        email="smoke@test.com",
        hashed_password="dummy_hash",
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    assert user.id is not None
    assert user.email == "smoke@test.com"


def test_admin_user_fixture(admin_user):
    assert admin_user["role"] == "admin"
    assert admin_user["is_active"] is True
    assert admin_user["email"] == "admin@example.com"


def test_test_user_fixture(test_user):
    assert test_user["role"] == "user"
    assert test_user["is_active"] is True


def test_health_endpoint(client):
    """Verify the FastAPI app responds via TestClient."""
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert "status" in body
    assert "version" in body
    assert "checks" in body
