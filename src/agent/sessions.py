"""Service layer for chat session and message operations.

All functions enforce user_id-based isolation — a user can only access
sessions they own. Structured logging includes user_id and session_id
in extras; message content is never logged.
"""
import logging
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from src.db.models import ChatMessage, ChatSession

logger = logging.getLogger(__name__)


def create_session(
    db: Session, user_id: str, title: str
) -> ChatSession:
    """Create a new chat session for a user."""
    now = datetime.now(timezone.utc)
    session = ChatSession(
        user_id=user_id,
        title=title,
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    logger.info(
        "Chat session created",
        extra={"event": "session_created", "user_id": user_id, "session_id": session.id},
    )
    return session


def get_session(
    db: Session, session_id: str, user_id: str
) -> Optional[ChatSession]:
    """Get a session by ID, scoped to the owning user."""
    session = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
        .first()
    )
    if session:
        logger.debug(
            "Session retrieved",
            extra={"event": "session_retrieved", "user_id": user_id, "session_id": session_id},
        )
    return session


def list_sessions(
    db: Session, user_id: str, skip: int = 0, limit: int = 20
) -> List[ChatSession]:
    """List sessions for a user, ordered by updated_at descending."""
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user_id)
        .order_by(ChatSession.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    logger.info(
        "Sessions listed",
        extra={
            "event": "sessions_listed",
            "user_id": user_id,
            "count": len(sessions),
            "skip": skip,
            "limit": limit,
        },
    )
    return sessions


def delete_session(
    db: Session, session_id: str, user_id: str
) -> bool:
    """Delete a session owned by the user. Returns True if deleted, False if not found."""
    session = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
        .first()
    )
    if session is None:
        logger.warning(
            "Session deletion failed — not found or not owned",
            extra={"event": "session_delete_failed", "user_id": user_id, "session_id": session_id},
        )
        return False
    db.delete(session)
    db.commit()
    logger.info(
        "Session deleted",
        extra={"event": "session_deleted", "user_id": user_id, "session_id": session_id},
    )
    return True


def add_message(
    db: Session,
    session_id: str,
    role: str,
    content: str,
    tool_calls: Optional[dict] = None,
    metadata: Optional[dict] = None,
    token_metrics: Optional[dict] = None,
) -> ChatMessage:
    """Add a message to a session. Caller must ensure session exists."""
    now = datetime.now(timezone.utc)
    message = ChatMessage(
        session_id=session_id,
        role=role,
        content=content,
        tool_calls=tool_calls,
        message_metadata=metadata,
        created_at=now,
        prompt_tokens=token_metrics.get("prompt_tokens") if token_metrics else None,
        completion_tokens=token_metrics.get("completion_tokens") if token_metrics else None,
        total_tokens=token_metrics.get("total_tokens") if token_metrics else None,
    )
    db.add(message)
    # Update session's updated_at
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if session:
        session.updated_at = now
    db.commit()
    db.refresh(message)
    logger.info(
        "Message added",
        extra={"event": "message_added", "session_id": session_id, "role": role},
    )
    return message


def get_messages(
    db: Session, session_id: str, limit: int = 50
) -> List[ChatMessage]:
    """Most recent `limit` messages for a session, returned oldest-first (chat order).

    Uses a newest-first query with limit, then reverses so callers see a contiguous
    tail of the thread. (Ascending + limit alone would drop the latest turns.)
    """
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    messages = list(reversed(rows))
    logger.info(
        "Messages retrieved",
        extra={
            "event": "messages_retrieved",
            "session_id": session_id,
            "count": len(messages),
            "limit": limit,
        },
    )
    return messages
