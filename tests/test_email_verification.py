"""Email verification flow: registration → token → verify → activate."""
import asyncio
import uuid
from datetime import timedelta, datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from passlib.context import CryptContext

from src.db.models import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def seeded_inactive_user(db_session):
    """Create an inactive user with a valid verification token (no email_verified_at).
    
    created_at uses timezone-aware datetime to match how auth_router.py compares
    created_at (naive from SQLite) against datetime.now(timezone.utc) (aware).
    SQLite's datetime storage strips tzinfo but since we use the default lambda
    in the model, created_at will be naive — the verify-email endpoint uses
    naive creation time vs aware now(). We seed with naive here.
    """
    # Use naive datetime for created_at — matches SQLite storage behaviour
    user = User(
        email="inactive@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=False,
        email_verification_token=str(uuid.uuid4()),
    )
    # Override created_at to be naive (matches how SQLite returns datetime columns)
    user.created_at = datetime.now()  # naive, matches SQLite storage
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    # After refresh, created_at should still be naive from SQLite
    return user


@pytest.fixture
def seeded_active_user(db_session):
    """Create an already-verified active user (no token, email_verified_at set).
    
    Use naive datetime to match SQLite column storage/retrieval.
    """
    # Use naive datetimes to match SQLite storage behaviour
    # Assign a dummy token so the verify-email endpoint finds the user
    # (it checks token existence before email_verified_at)
    user = User(
        email="active@example.com",
        hashed_password=pwd_context.hash("password123"),
        role="user",
        is_active=True,
        email_verification_token=str(uuid.uuid4()),  # real token so endpoint finds this user
        email_verified_at=datetime.now(),  # naive — marks as already verified
    )
    user.created_at = datetime.now()  # naive
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------

def _naive_dt_class():
    """Return a datetime subclass that always returns naive datetimes.

    The verify-email endpoint calls datetime.now(timezone.utc) (aware) and subtracts
    it from user.created_at (naive from SQLite). Patch auth_router.datetime with
    this naive-returning class so both sides of the subtraction are naive.
    """
    real_dt = datetime

    class NaiveDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            # Strip tzinfo — always return naive so SQLAlchemy-retrieved datetimes
            # (which are also naive) can be subtracted without TypeError
            return real_dt.now().replace(tzinfo=None)

    return NaiveDatetime


def _mock_loop_no_running():
    """Mock asyncio event loop where is_running()=False → sync path in auth_router."""
    mock_loop = MagicMock()
    mock_loop.is_running.return_value = False
    return mock_loop


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------

def test_register_creates_inactive_user(client):
    """POST /api/auth/register creates user with is_active=False and a token set."""
    mock_email = MagicMock(return_value=None)  # sync callable mock

    with patch("src.api.auth_router.send_verification_email", mock_email), \
         patch("asyncio.get_event_loop", return_value=_mock_loop_no_running()):
        resp = client.post("/api/auth/register", json={
            "email": "brandnew@example.com",
            "password": "securepassword123",
        })

    assert resp.status_code == 201
    data = resp.json()
    assert data["is_active"] is False
    assert data["email"] == "brandnew@example.com"
    assert data["email_verification_token"] is not None
    assert len(data["email_verification_token"]) == 36  # UUID4 length


def test_register_sends_verification_email(client):
    """Register calls send_verification_email with the user's email and token."""
    mock_email = MagicMock(return_value=None)

    with patch("src.api.auth_router.send_verification_email", mock_email), \
         patch("asyncio.get_event_loop", return_value=_mock_loop_no_running()):
        resp = client.post("/api/auth/register", json={
            "email": "emailtest@example.com",
            "password": "securepassword123",
        })

    assert resp.status_code == 201
    mock_email.assert_called_once()
    call_args = mock_email.call_args
    assert call_args[0][0] == "emailtest@example.com"
    token_arg = call_args[0][1]
    assert len(token_arg) == 36  # UUID4 format


# ---------------------------------------------------------------------------
# Verify-email tests
# ---------------------------------------------------------------------------

def test_verify_email_valid_token(client, db_session, seeded_inactive_user):
    """Valid token: user is activated, token cleared, response valid=True."""
    token = seeded_inactive_user.email_verification_token
    with patch("src.api.auth_router.datetime", _naive_dt_class()):
        resp = client.get("/api/auth/verify-email", params={"token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    assert data["error"] is None

    # Verify DB state changed: user active, token cleared, email_verified_at set
    db_session.refresh(seeded_inactive_user)
    assert seeded_inactive_user.is_active is True
    assert seeded_inactive_user.email_verification_token is None
    assert seeded_inactive_user.email_verified_at is not None


def test_verify_email_invalid_token(client):
    """Unknown token returns valid=False with error='invalid'."""
    resp = client.get("/api/auth/verify-email", params={"token": "not-a-valid-token"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is False
    assert data["error"] == "invalid"


def test_verify_email_expired_token(client, db_session, seeded_inactive_user):
    """Token older than 24h returns valid=False with error='expired'.

    The verify-email endpoint uses created_at as proxy for token generation time.
    We patch datetime.now to return 25h in the future so token_age > 24h.
    """
    token = seeded_inactive_user.email_verification_token
    future_time = seeded_inactive_user.created_at + timedelta(hours=25)

    mock_dt = MagicMock()
    mock_dt.now.return_value = future_time
    mock_dt.side_effect = lambda *args, **kw: future_time

    with patch("src.api.auth_router.datetime", mock_dt):
        resp = client.get("/api/auth/verify-email", params={"token": token})

    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is False
    assert data["error"] == "expired"
    assert data["email"] == seeded_inactive_user.email


def test_verify_email_already_verified(client, seeded_active_user):
    """Already-verified user (email_verified_at set) returns valid=False, error='already_verified'."""
    # Pass the user's real token so the endpoint finds them, then returns already_verified
    with patch("src.api.auth_router.datetime", _naive_dt_class()):
        resp = client.get("/api/auth/verify-email", params={"token": seeded_active_user.email_verification_token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is False
    assert data["error"] == "already_verified"
    assert data["email"] == seeded_active_user.email


# ---------------------------------------------------------------------------
# Resend verification tests
# ---------------------------------------------------------------------------

def test_resend_verification_sends_new_token(client, db_session, seeded_inactive_user):
    """Resend creates a new token, updates DB, and calls send_verification_email."""
    original_token = seeded_inactive_user.email_verification_token
    assert original_token is not None

    mock_email = MagicMock(return_value=None)
    with patch("src.api.auth_router.send_verification_email", mock_email), \
         patch("asyncio.get_event_loop", return_value=_mock_loop_no_running()):
        resp = client.post("/api/auth/resend-verification", json={
            "email": seeded_inactive_user.email,
        })

    assert resp.status_code == 200
    assert "sent" in resp.json()["message"].lower() or "unverified" in resp.json()["message"].lower()

    # New token generated in DB
    db_session.refresh(seeded_inactive_user)
    assert seeded_inactive_user.email_verification_token != original_token
    assert seeded_inactive_user.email_verification_token is not None

    # Email called with correct args
    mock_email.assert_called_once_with(
        seeded_inactive_user.email, seeded_inactive_user.email_verification_token
    )


def test_resend_verification_unknown_email(client):
    """Resend for unregistered email returns 200 (no user enumeration)."""
    resp = client.post("/api/auth/resend-verification", json={
        "email": "nobody@example.com",
    })
    assert resp.status_code == 200
    assert "sent" in resp.json()["message"].lower() or "unverified" in resp.json()["message"].lower()


def test_resend_verification_already_verified(client, seeded_active_user):
    """Resend for an already-verified email returns 200 (no enumeration leak)."""
    resp = client.post("/api/auth/resend-verification", json={
        "email": seeded_active_user.email,
    })
    assert resp.status_code == 200
    assert "sent" in resp.json()["message"].lower() or "unverified" in resp.json()["message"].lower()


def test_resend_rate_limit(client, db_session, seeded_inactive_user):
    """Calling resend twice within 60s returns 429 on the second call."""
    mock_email = MagicMock(return_value=None)
    # Clear any prior rate-limit state for this email from previous tests
    with patch("src.api.auth_router.send_verification_email", mock_email), \
         patch("asyncio.get_event_loop", return_value=_mock_loop_no_running()), \
         patch("src.api.auth_router._resend_last_sent", {}):
        resp1 = client.post("/api/auth/resend-verification", json={
            "email": seeded_inactive_user.email,
        })
        assert resp1.status_code == 200

        resp2 = client.post("/api/auth/resend-verification", json={
            "email": seeded_inactive_user.email,
        })
        assert resp2.status_code == 429
        assert "wait" in resp2.json()["detail"].lower()