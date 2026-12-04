"""FastAPI router for chat session and message endpoints.

All endpoints enforce user isolation via get_current_active_user dependency.
Failed session access attempts (404s) log the requesting user_id and
target session_id for audit trails.
"""
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.db.schemas import MessageCreate, MessageFeedbackUpdate, MessageResponse, SessionCreate, SessionResponse
from src.core.auth import get_current_active_user
from src.db.database import get_db
from src.db.models import ChatMessage, User
from src.agent.sessions import (
    add_message,
    create_session,
    delete_session,
    get_messages,
    get_session,
    list_sessions,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post(
    "",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a chat session",
    include_in_schema=False,
)
@router.post(
    "/",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a chat session",
)
def create_session_endpoint(
    body: SessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SessionResponse:
    """Create a new chat session for the authenticated user."""
    session = create_session(db, user_id=current_user.id, title=body.title)
    return SessionResponse.model_validate(session)


@router.get(
    "",
    response_model=List[SessionResponse],
    summary="List chat sessions",
    include_in_schema=False,
)
@router.get(
    "/",
    response_model=List[SessionResponse],
    summary="List chat sessions",
)
def list_sessions_endpoint(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[SessionResponse]:
    """List chat sessions for the authenticated user."""
    sessions = list_sessions(db, user_id=current_user.id, skip=skip, limit=limit)
    return [SessionResponse.model_validate(s) for s in sessions]


@router.get(
    "/{session_id}",
    response_model=SessionResponse,
    summary="Get a chat session",
    responses={404: {"description": "Session not found"}},
)
def get_session_endpoint(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SessionResponse:
    """Get a specific chat session by ID."""
    session = get_session(db, session_id=session_id, user_id=current_user.id)
    if session is None:
        logger.warning(
            "Session access denied — not found or not owned",
            extra={
                "event": "session_access_denied",
                "user_id": current_user.id,
                "session_id": session_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return SessionResponse.model_validate(session)


@router.get(
    "/{session_id}/messages",
    response_model=List[MessageResponse],
    summary="List messages in a session",
    responses={404: {"description": "Session not found"}},
)
def list_messages_endpoint(
    session_id: str,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[MessageResponse]:
    """List messages in a session. Returns 404 if session not found or not owned."""
    session = get_session(db, session_id=session_id, user_id=current_user.id)
    if session is None:
        logger.warning(
            "Messages access denied — session not found or not owned",
            extra={
                "event": "messages_access_denied",
                "user_id": current_user.id,
                "session_id": session_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    messages = get_messages(db, session_id=session_id, limit=limit)
    return [MessageResponse.model_validate(m) for m in messages]


@router.post(
    "/{session_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a message to a session",
    responses={404: {"description": "Session not found"}},
)
def add_message_endpoint(
    session_id: str,
    body: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> MessageResponse:
    """Add a message to a session. Returns 404 if session not found or not owned."""
    session = get_session(db, session_id=session_id, user_id=current_user.id)
    if session is None:
        logger.warning(
            "Message add denied — session not found or not owned",
            extra={
                "event": "message_add_denied",
                "user_id": current_user.id,
                "session_id": session_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    message = add_message(
        db,
        session_id=session_id,
        role=body.role,
        content=body.content,
        tool_calls=body.tool_calls,
        metadata=body.message_metadata,
    )
    return MessageResponse.model_validate(message)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a chat session",
    responses={404: {"description": "Session not found"}},
)
def delete_session_endpoint(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> None:
    """Delete a chat session. Returns 404 if session not found or not owned."""
    deleted = delete_session(db, session_id=session_id, user_id=current_user.id)
    if not deleted:
        logger.warning(
            "Session deletion denied — not found or not owned",
            extra={
                "event": "session_delete_denied",
                "user_id": current_user.id,
                "session_id": session_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )


@router.patch(
    "/{session_id}/messages/{message_id}/feedback",
    response_model=MessageResponse,
    summary="Update message feedback (like/dislike)",
    responses={
        404: {"description": "Session or message not found"},
        422: {"description": "Invalid feedback value"},
    },
)
def update_message_feedback_endpoint(
    session_id: str,
    message_id: str,
    body: MessageFeedbackUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> MessageResponse:
    """Update feedback for a message. Returns 404 if session/message not found or not owned."""
    session = get_session(db, session_id=session_id, user_id=current_user.id)
    if session is None:
        logger.warning(
            "Feedback update denied — session not found or not owned",
            extra={
                "event": "feedback_update_denied",
                "user_id": current_user.id,
                "session_id": session_id,
                "message_id": message_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    message = db.query(ChatMessage).filter(
        ChatMessage.id == message_id,
        ChatMessage.session_id == session_id,
    ).first()
    if message is None:
        logger.warning(
            "Feedback update denied — message not found",
            extra={
                "event": "feedback_update_denied",
                "user_id": current_user.id,
                "session_id": session_id,
                "message_id": message_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    payload = body.model_dump(exclude_unset=True)
    if "feedback" in payload:
        message.feedback = payload["feedback"]
    if "feedback_text" in payload:
        raw_ft = payload["feedback_text"]
        if raw_ft is None:
            message.feedback_text = None
        else:
            message.feedback_text = (raw_ft.strip() or None) if isinstance(raw_ft, str) else None
    elif "feedback" in payload and payload["feedback"] is None:
        message.feedback_text = None
    db.commit()
    db.refresh(message)
    logger.info(
        "Message feedback updated",
        extra={
            "event": "feedback_updated",
            "user_id": current_user.id,
            "session_id": session_id,
            "message_id": message_id,
            "feedback": message.feedback,
            "has_feedback_text": bool(message.feedback_text),
        },
    )
    return MessageResponse.model_validate(message)
