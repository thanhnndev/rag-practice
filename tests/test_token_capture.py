"""Tests for T04: Verify token capture end-to-end.

Verifies:
- ChatMessage ORM model has the 3 new token columns
- add_message() accepts and stores token_metrics
- token_metrics columns accept None (nullable)
"""
import sys
sys.path.insert(0, "/home/thanhnndev/develop/ai.20k/A20-App-036")

# ─── ORM model structure tests ───────────────────────────────────────────────


def test_chatmessage_has_token_columns():
    """ChatMessage ORM model must define prompt_tokens, completion_tokens, total_tokens."""
    from src.db.models import ChatMessage

    cols = {c.name for c in ChatMessage.__table__.columns}
    assert "prompt_tokens" in cols, "prompt_tokens column must exist on ChatMessage"
    assert "completion_tokens" in cols, "completion_tokens column must exist on ChatMessage"
    assert "total_tokens" in cols, "total_tokens column must exist on ChatMessage"
    print("✅ ChatMessage has all three token columns")


def test_token_columns_are_nullable():
    """Token columns must be nullable so messages without usage data are not rejected."""
    from src.db.models import ChatMessage

    for col_name in ("prompt_tokens", "completion_tokens", "total_tokens"):
        col = ChatMessage.__table__.columns[col_name]
        assert col.nullable, f"{col_name} must be nullable"
    print("✅ All token columns are nullable")


def test_add_message_signature_accepts_token_metrics():
    """add_message() must accept token_metrics as a keyword argument."""
    from src.agent.sessions import add_message
    import inspect

    sig = inspect.signature(add_message)
    assert "token_metrics" in sig.parameters, "add_message must have token_metrics parameter"
    print("✅ add_message() accepts token_metrics kwarg")


def test_token_columns_in_sessions_module():
    """sessions.py must reference the token_metrics kwarg when calling add_message."""
    with open("/home/thanhnndev/develop/ai.20k/A20-App-036/src/agent/sessions.py") as f:
        content = f.read()

    assert "token_metrics" in content, "sessions.py must reference token_metrics"
    print("✅ sessions.py handles token_metrics")


# ─── Integration-level DB write test ────────────────────────────────────────


def test_add_message_stores_token_metrics(tmp_sqlite_db, sample_user, sample_session):
    """add_message() with token_metrics kwarg stores values in the DB row."""
    from src.agent.sessions import add_message
    from src.db.models import ChatMessage

    msg = add_message(
        db=tmp_sqlite_db,
        session_id=sample_session.id,
        role="assistant",
        content="Hello",
        token_metrics={
            "prompt_tokens": 10,
            "completion_tokens": 20,
            "total_tokens": 30,
        },
    )
    row = tmp_sqlite_db.query(ChatMessage).filter_by(id=msg.id).first()
    assert row is not None, "Message should be persisted"
    assert row.prompt_tokens == 10, f"prompt_tokens should be 10, got {row.prompt_tokens}"
    assert row.completion_tokens == 20, f"completion_tokens should be 20, got {row.completion_tokens}"
    assert row.total_tokens == 30, f"total_tokens should be 30, got {row.total_tokens}"
    print("✅ add_message stores token_metrics in DB row")


def test_token_metrics_nullable_on_write(tmp_sqlite_db, sample_user, sample_session):
    """add_message() without token_metrics (or None values) must succeed."""
    from src.agent.sessions import add_message
    from src.db.models import ChatMessage

    # No token_metrics at all
    msg1 = add_message(
        db=tmp_sqlite_db,
        session_id=sample_session.id,
        role="user",
        content="Hello world",
    )
    row1 = tmp_sqlite_db.query(ChatMessage).filter_by(id=msg1.id).first()
    assert row1 is not None
    assert row1.prompt_tokens is None
    assert row1.completion_tokens is None
    assert row1.total_tokens is None

    # token_metrics with None values
    msg2 = add_message(
        db=tmp_sqlite_db,
        session_id=sample_session.id,
        role="assistant",
        content="Hi there",
        token_metrics={
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
        },
    )
    row2 = tmp_sqlite_db.query(ChatMessage).filter_by(id=msg2.id).first()
    assert row2 is not None
    assert row2.prompt_tokens is None
    assert row2.completion_tokens is None
    assert row2.total_tokens is None

    print("✅ add_message accepts None token_metrics without error")


# ─── Fixtures (reuse from existing test suite) ──────────────────────────────
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.db.database import Base


@pytest.fixture
def tmp_sqlite_db():
    """In-memory SQLite DB with all tables created (ORM model defines token columns)."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()


@pytest.fixture
def sample_user(tmp_sqlite_db):
    """A test user in the DB."""
    from src.db.models import User, UserRole
    from datetime import datetime, timezone

    user = User(
        id="test-user-t04",
        email="t04@test.com",
        hashed_password="hashed",
        role=UserRole.user,
        created_at=datetime.now(timezone.utc),
    )
    tmp_sqlite_db.add(user)
    tmp_sqlite_db.commit()
    return user


@pytest.fixture
def sample_session(tmp_sqlite_db, sample_user):
    """A test chat session."""
    from src.db.models import ChatSession
    from datetime import datetime, timezone

    session = ChatSession(
        id="test-session-t04",
        user_id=sample_user.id,
        title="Test session T04",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    tmp_sqlite_db.add(session)
    tmp_sqlite_db.commit()
    return session


if __name__ == "__main__":
    test_chatmessage_has_token_columns()
    test_token_columns_are_nullable()
    test_add_message_signature_accepts_token_metrics()
    test_token_columns_in_sessions_module()
    test_add_message_stores_token_metrics.__wrapped__()
    test_token_metrics_nullable_on_write.__wrapped__()
    print("\n✅ All T04 tests passed")
