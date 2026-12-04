"""Tests for admin feedback and logs endpoints."""
from datetime import datetime, timezone
import json
import os
import tempfile

import bcrypt
from src.core.auth import hash_password
from src.core.auth import create_access_token
from src.db.models import ChatMessage, ChatSession, MessageRole, User
# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _admin_jwt(email="admin@example.com"):
    """Generate admin JWT directly to avoid rate limiting from login calls."""
    return create_access_token(data={"sub": email})


def _user_jwt(email="testuser@example.com"):
    """Generate regular user JWT."""
    return create_access_token(data={"sub": email})


# ---------------------------------------------------------------------------
# Feedback endpoint tests
# ---------------------------------------------------------------------------


def test_admin_list_feedback_200(client, db_session, admin_user):
    """Admin can list messages with feedback, sorted newest-first."""
    # Create a user with feedback messages
    user = User(
        email="feedback_user@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Feedback Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg1 = ChatMessage(
        session_id=session.id,
        role=MessageRole.assistant,
        content="Hi",
        feedback=1,
        feedback_text="Very helpful explanation",
    )
    msg2 = ChatMessage(session_id=session.id, role=MessageRole.assistant, content="Good answer", feedback=1)
    msg3 = ChatMessage(session_id=session.id, role=MessageRole.user, content="Neutral", feedback=None)
    msg1.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    msg2.created_at = datetime(2024, 1, 2, tzinfo=timezone.utc)
    db_session.add_all([msg1, msg2, msg3])
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/feedback",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2  # Only messages with feedback != null
    assert len(data["items"]) == 2
    # Newest first
    assert data["items"][0]["content"] == "Good answer"
    assert data["items"][1]["content"] == "Hi"
    assert data["items"][1]["feedback_text"] == "Very helpful explanation"


def test_admin_list_feedback_search_matches_feedback_text(client, db_session, admin_user):
    """Search also matches feedback_text (user comment)."""
    user = User(
        email="ft_search_user@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="FT Search")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg = ChatMessage(
        session_id=session.id,
        role=MessageRole.assistant,
        content="OK",
        feedback=1,
        feedback_text="Tuyệt vời về python",
    )
    db_session.add(msg)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/feedback?search=python",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["feedback_text"] == "Tuyệt vời về python"


def test_admin_list_feedback_filter_by_value(client, db_session, admin_user):
    """Feedback filter returns only matching thumbs-up or thumbs-down messages."""
    user = User(
        email="filter_user@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Filter Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg_up = ChatMessage(session_id=session.id, role=MessageRole.assistant, content="Liked", feedback=1)
    msg_down = ChatMessage(session_id=session.id, role=MessageRole.assistant, content="Disliked", feedback=-1)
    db_session.add_all([msg_up, msg_down])
    db_session.commit()

    token = _admin_jwt()
    resp_up = client.get(
        "/api/admin/feedback?feedback_value=1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_up.status_code == 200
    assert resp_up.json()["total"] == 1
    assert resp_up.json()["items"][0]["content"] == "Liked"
    assert resp_up.json()["items"][0]["feedback"] == 1

    resp_down = client.get(
        "/api/admin/feedback?feedback_value=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_down.status_code == 200
    assert resp_down.json()["total"] == 1
    assert resp_down.json()["items"][0]["content"] == "Disliked"
    assert resp_down.json()["items"][0]["feedback"] == -1


def test_admin_list_feedback_search(client, db_session, admin_user):
    """Search filter returns only messages with matching content substring."""
    user = User(
        email="search_user@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Search Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg1 = ChatMessage(session_id=session.id, role=MessageRole.assistant, content="Python is great", feedback=1)
    msg2 = ChatMessage(session_id=session.id, role=MessageRole.assistant, content="JavaScript is fine", feedback=1)
    db_session.add_all([msg1, msg2])
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/feedback?search=python",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["content"] == "Python is great"


def test_admin_list_feedback_pagination(client, db_session, admin_user):
    """Pagination with skip/limit works correctly with accurate total."""
    user = User(
        email="paged_user@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="Paginated Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    for i in range(5):
        msg = ChatMessage(session_id=session.id, role=MessageRole.assistant, content=f"Message {i}", feedback=1)
        db_session.add(msg)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/feedback?skip=1&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 5
    assert len(data["items"]) == 2
    assert data["skip"] == 1
    assert data["limit"] == 2


def test_admin_list_feedback_empty(client, db_session, admin_user):
    """Returns empty list with total=0 when no feedback exists."""
    user = User(
        email="nofeedback@example.com",
        hashed_password=hash_password("password123"),
        role="user",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    session = ChatSession(user_id=user.id, title="No Feedback Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    msg = ChatMessage(session_id=session.id, role=MessageRole.user, content="No feedback here", feedback=None)
    db_session.add(msg)
    db_session.commit()

    token = _admin_jwt()
    resp = client.get(
        "/api/admin/feedback",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


# ---------------------------------------------------------------------------
# RBAC — feedback endpoint
# ---------------------------------------------------------------------------


def test_admin_list_feedback_rejects_unauthenticated(client):
    """Feedback endpoint returns 401 without token."""
    resp = client.get("/api/admin/feedback")
    assert resp.status_code == 401


def test_admin_list_feedback_rejects_non_admin(client, test_user):
    """Feedback endpoint returns 403 for non-admin user."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/feedback",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Logs endpoint tests
# ---------------------------------------------------------------------------


def test_admin_list_logs_200(client, admin_user):
    """Admin can list logs with pagination."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        for i in range(3):
            json.dump(
                {"timestamp": "2024-01-01T00:00:00Z", "level": "INFO", "message": f"Log entry {i}"},
                f,
            )
            f.write("\n")
        temp_path = f.name

    try:
        # Patch LOG_FILE_PATH to point to our temp file
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["entries"]) == 3
        assert data["entries"][0]["message"] == "Log entry 0"

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_filter_by_level(client, admin_user):
    """Level filter returns only matching log entries (case-insensitive)."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        json.dump({"timestamp": "2024-01-01T00:00:00Z", "level": "INFO", "message": "Info message"}, f)
        f.write("\n")
        json.dump({"timestamp": "2024-01-01T00:00:01Z", "level": "ERROR", "message": "Error message"}, f)
        f.write("\n")
        json.dump({"timestamp": "2024-01-01T00:00:02Z", "level": "WARNING", "message": "Warn message"}, f)
        f.write("\n")
        temp_path = f.name

    try:
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs?level=error",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["entries"][0]["message"] == "Error message"
        assert data["entries"][0]["level"] == "ERROR"

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_filter_by_request_id(client, admin_user):
    """Request_id filter returns only matching log entries (exact match)."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        json.dump({"timestamp": "2024-01-01T00:00:00Z", "level": "INFO", "message": "First", "request_id": "req-abc"}, f)
        f.write("\n")
        json.dump({"timestamp": "2024-01-01T00:00:01Z", "level": "INFO", "message": "Second", "request_id": "req-xyz"}, f)
        f.write("\n")
        temp_path = f.name

    try:
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs?request_id=req-abc",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["entries"][0]["message"] == "First"

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_filter_by_search(client, admin_user):
    """Search filter returns only entries where message contains the substring."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        json.dump({"timestamp": "2024-01-01T00:00:00Z", "level": "INFO", "message": "Database query succeeded"}, f)
        f.write("\n")
        json.dump({"timestamp": "2024-01-01T00:00:01Z", "level": "INFO", "message": "Cache miss for key foo"}, f)
        f.write("\n")
        json.dump({"timestamp": "2024-01-01T00:00:02Z", "level": "INFO", "message": "Cache miss for key bar"}, f)
        f.write("\n")
        temp_path = f.name

    try:
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs?search=cache",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        for entry in data["entries"]:
            assert "cache" in entry["message"].lower()

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_pagination(client, admin_user):
    """Pagination returns correct slice of filtered entries with accurate total."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        for i in range(5):
            json.dump({"timestamp": "2024-01-01T00:00:00Z", "level": "INFO", "message": f"Entry {i}"}, f)
            f.write("\n")
        temp_path = f.name

    try:
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs?skip=2&limit=2",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["entries"]) == 2
        assert data["skip"] == 2
        assert data["limit"] == 2

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_empty_file(client, admin_user):
    """Returns empty list with total=0 when log file is empty or absent."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", dir=".logs", delete=False
    ) as f:
        temp_path = f.name

    try:
        import src.api.admin_router as ar

        original = ar.LOG_FILE_PATH
        ar.LOG_FILE_PATH = temp_path

        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"] == []
        assert data["total"] == 0

        ar.LOG_FILE_PATH = original
        os.unlink(temp_path)
    except Exception:
        import src.api.admin_router as ar
        ar.LOG_FILE_PATH = ".logs/app.jsonl"
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def test_admin_list_logs_file_unreadable_returns_503(client, admin_user, monkeypatch):
    """Returns 503 when log file is unreadable (permissions / OS error).

    Patches the builtins.open() call so that even if the file path exists,
    reading it raises an OSError.
    """
    import src.api.admin_router as ar
    import builtins

    original_path = ar.LOG_FILE_PATH
    ar.LOG_FILE_PATH = "/tmp/fake_log_file.jsonl"

    _original_open = builtins.open

    def _failing_open(path, mode="r", **kwargs):
        if str(path) == original_path or str(path) == "/tmp/fake_log_file.jsonl":
            raise OSError("permission denied")
        return _original_open(path, mode, **kwargs)

    monkeypatch.setattr(builtins, "open", _failing_open)

    try:
        token = _admin_jwt()
        resp = client.get(
            "/api/admin/logs",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 503
        assert "unavailable" in resp.json()["detail"].lower()
    finally:
        ar.LOG_FILE_PATH = original_path
        monkeypatch.setattr(builtins, "open", _original_open)


# ---------------------------------------------------------------------------
# RBAC — logs endpoint
# ---------------------------------------------------------------------------


def test_admin_list_logs_rejects_unauthenticated(client):
    """Logs endpoint returns 401 without token."""
    resp = client.get("/api/admin/logs")
    assert resp.status_code == 401


def test_admin_list_logs_rejects_non_admin(client, test_user):
    """Logs endpoint returns 403 for non-admin user."""
    token = _user_jwt()
    resp = client.get(
        "/api/admin/logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403