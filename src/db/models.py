"""SQLAlchemy ORM models for authentication and authorization."""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Enum, Text, JSON, Integer, Float, inspect, text
from sqlalchemy.orm import relationship

from src.db.database import Base, get_db, engine

from src.core.logging import get_logger


class UserRole(str, enum.Enum):
    """User roles for RBAC enforcement."""
    admin = "admin"
    user = "user"


class MessageRole(str, enum.Enum):
    """Message role for chat conversations."""
    system = "system"
    user = "user"
    assistant = "assistant"
    tool = "tool"


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(
        Enum(UserRole, native_enum=False),
        nullable=False,
        default=UserRole.user,
    )
    is_active = Column(Boolean, default=True, nullable=False)
    email_verification_token = Column(String(36), nullable=True, index=True)
    email_verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    api_keys = relationship("ApiKey", back_populates="user")
    chat_sessions = relationship("ChatSession", back_populates="user")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    key_hash = Column(String(255), nullable=False, index=True)
    name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="api_keys")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )
    user = relationship("User", back_populates="chat_sessions")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(Enum(MessageRole, native_enum=False), nullable=False)
    content = Column(Text, nullable=False)
    tool_calls = Column(JSON, nullable=True)
    message_metadata = Column(JSON, nullable=True, name="metadata_")
    feedback = Column(Integer, nullable=True, default=None)
    feedback_text = Column(Text, nullable=True, default=None)
    prompt_tokens = Column(Integer, nullable=True, default=None)
    completion_tokens = Column(Integer, nullable=True, default=None)
    total_tokens = Column(Integer, nullable=True, default=None)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    session = relationship("ChatSession", back_populates="messages")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    request_id = Column(String(36), nullable=False, index=True)
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)
    status_code = Column(Integer, nullable=False)
    duration_ms = Column(Float, nullable=False)
    ip = Column(String(45), nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


def init_db(engine_instance=engine):
    """Create tables and reconcile lightweight schema drift for existing DBs."""
    Base.metadata.create_all(bind=engine_instance)
    add_user_profile_columns(engine_instance)
    add_user_email_verification_columns(engine_instance)
    add_feedback_column(engine_instance)
    add_feedback_text_column(engine_instance)
    add_token_columns(engine_instance)


def add_user_profile_columns(engine_instance=engine):
    """Ensure optional profile columns exist for existing users tables."""
    try:
        inspector = inspect(engine_instance)
        if "users" not in inspector.get_table_names():
            return

        existing_columns = {column["name"] for column in inspector.get_columns("users")}
        statements = []

        if "full_name" not in existing_columns:
            statements.append(text("ALTER TABLE users ADD COLUMN full_name VARCHAR(255)"))

        if not statements:
            return

        with engine_instance.connect() as conn:
            for statement in statements:
                conn.execute(statement)
            conn.commit()

        get_logger(component="models").info(
            "User profile columns ensured on users."
        )
    except Exception as exc:
        get_logger(component="models").warning(
            "Could not add user profile columns: %s", exc
        )


def add_user_email_verification_columns(engine_instance=engine):
    """Ensure email verification columns exist for pre-verification databases.

    create_all() does not alter existing tables, so deployments with an older
    users table need these columns added before any ORM User query runs.
    """
    try:
        inspector = inspect(engine_instance)
        if "users" not in inspector.get_table_names():
            return

        existing_columns = {column["name"] for column in inspector.get_columns("users")}
        statements = []

        if "email_verification_token" not in existing_columns:
            statements.append(
                text("ALTER TABLE users ADD COLUMN email_verification_token VARCHAR(36)")
            )
        if "email_verified_at" not in existing_columns:
            statements.append(
                text("ALTER TABLE users ADD COLUMN email_verified_at TIMESTAMP")
            )

        if not statements:
            return

        with engine_instance.connect() as conn:
            for statement in statements:
                conn.execute(statement)
            if engine_instance.dialect.name.lower() == "postgresql":
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_users_email_verification_token "
                        "ON users (email_verification_token)"
                    )
                )
            conn.commit()

        get_logger(component="models").info(
            "Email verification columns ensured on users."
        )
    except Exception as exc:
        get_logger(component="models").warning(
            "Could not add email verification columns: %s", exc
        )


def add_feedback_column(engine_instance=engine):
    """Add feedback column to chat_messages for existing databases.

    create_all() is a no-op on existing tables, so this raw SQL migration
    ensures the column exists even when the table was created before this
    field was added to the model.

    Uses dialect-aware SQL to handle different database backends:
    - PostgreSQL: IF NOT EXISTS supported in 9.6+
    - SQLite/MySQL: IF NOT EXISTS also supported
    - Others: falls back to error handling

    SECURITY NOTE: This function uses ONLY hardcoded string literals for the
    table name and column definition. This is intentional to prevent SQL injection.
    If this function is ever extended to accept dynamic table/column names from
    user input or external sources, those values MUST be validated against an
    allowlist of permitted identifiers before being used in SQL construction.
    """
    try:
        dialect_name = engine_instance.dialect.name.lower()

        # SECURITY: All SQL literals are hardcoded - no user input flows into SQL.
        # The table name "chat_messages" and column "feedback INTEGER" are constants.
        if dialect_name == "postgresql":
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback INTEGER"
            )
        elif dialect_name in ("sqlite", "mysql"):
            # SQLite and MySQL also support IF NOT EXISTS
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback INTEGER"
            )
        else:
            # For other dialects, try PostgreSQL syntax (may fail on unsupported DBs)
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback INTEGER"
            )

        with engine_instance.connect() as conn:
            conn.execute(sql)
            conn.commit()
        get_logger(component="models").info("Feedback column ensured on chat_messages.")
    except Exception as exc:
        get_logger(component="models").warning(
            "Could not add feedback column (may already exist or unsupported dialect): %s", exc
        )


def add_feedback_text_column(engine_instance=engine):
    """Add optional feedback_text (user comment) on chat_messages.

    SECURITY: SQL uses only hardcoded identifiers; no user input in DDL.
    """
    try:
        dialect_name = engine_instance.dialect.name.lower()
        if dialect_name == "postgresql":
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback_text TEXT"
            )
        elif dialect_name in ("sqlite", "mysql"):
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback_text TEXT"
            )
        else:
            sql = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback_text TEXT"
            )
        with engine_instance.connect() as conn:
            conn.execute(sql)
            conn.commit()
        get_logger(component="models").info(
            "feedback_text column ensured on chat_messages."
        )
    except Exception as exc:
        get_logger(component="models").warning(
            "Could not add feedback_text column (may already exist or unsupported dialect): %s",
            exc,
        )


def add_token_columns(engine_instance=engine):
    """Add token usage columns to chat_messages for existing databases.

    create_all() is a no-op on existing tables, so this raw SQL migration
    ensures the three token columns exist even when the table was created
    before these fields were added to the model.

    Uses dialect-aware SQL to handle different database backends:
    - PostgreSQL: IF NOT EXISTS supported
    - SQLite/MySQL: IF NOT EXISTS also supported
    - Others: falls back to error handling

    SECURITY NOTE: This function uses ONLY hardcoded string literals for the
    table name and column definitions. This is intentional to prevent SQL injection.
    """
    try:
        dialect_name = engine_instance.dialect.name.lower()

        # SECURITY: All SQL literals are hardcoded - no user input flows into SQL.
        # Table name "chat_messages" and column definitions are constants.
        if dialect_name == "postgresql":
            sql_prompt = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS prompt_tokens INTEGER"
            )
            sql_completion = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS completion_tokens INTEGER"
            )
            sql_total = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS total_tokens INTEGER"
            )
        elif dialect_name in ("sqlite", "mysql"):
            sql_prompt = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS prompt_tokens INTEGER"
            )
            sql_completion = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS completion_tokens INTEGER"
            )
            sql_total = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS total_tokens INTEGER"
            )
        else:
            # For other dialects, try PostgreSQL syntax (may fail on unsupported DBs)
            sql_prompt = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS prompt_tokens INTEGER"
            )
            sql_completion = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS completion_tokens INTEGER"
            )
            sql_total = text(
                "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS total_tokens INTEGER"
            )

        with engine_instance.connect() as conn:
            conn.execute(sql_prompt)
            conn.execute(sql_completion)
            conn.execute(sql_total)
            conn.commit()
        get_logger(component="models").info("Token columns ensured on chat_messages.")
    except Exception as exc:
        get_logger(component="models").warning(
            "Could not add token columns (may already exist or unsupported dialect): %s", exc
        )
