"""Auth API router — register, login, verify-email, resend-verification, and API key management endpoints."""
import asyncio
import inspect
import logging
import secrets
import uuid
from datetime import timedelta, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.auth import (
    create_access_token,
    get_current_active_user,
    hash_api_key,
    hash_password,
    require_admin,
    require_api_key,
    verify_password,
)
from src.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, RATE_LIMIT_PER_KEY, ENVIRONMENT
from src.core.email import send_verification_email
from src.db.database import get_db
from src.db.models import ApiKey, User
from src.core.limiter import limiter
from src.db.schemas import (
    ApiKeyCreate,
    ApiKeyResponse,
    EmailVerifyResponse,
    ResendVerificationRequest,
    ResendVerificationResponse,
    Token,
    UserCreate,
    UserResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Cookie configuration constants
SESSION_COOKIE_NAME = "session"
SESSION_COOKIE_MAX_AGE = int(ACCESS_TOKEN_EXPIRE_MINUTES) * 60  # Convert minutes to seconds

# Rate limit tracking for resend verification (email -> last_sent_timestamp)
_resend_last_sent: dict[str, float] = {}
RESEND_COOLDOWN_SECONDS = 60.0


def _token_age_seconds(created_at: datetime) -> float:
    """Return verification token age while tolerating naive DB datetimes.

    SQLite strips timezone info from SQLAlchemy DateTime values, while
    PostgreSQL deployments may return aware values. Normalize both sides before
    subtraction so email verification does not fail after a successful register.
    """
    now = datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        now = now.replace(tzinfo=None)
    return (now - created_at).total_seconds()


def _dispatch_verification_email(email: str, token: str) -> None:
    """Send verification email from sync FastAPI routes without losing the coroutine.

    The auth endpoints are synchronous and usually run in a worker thread where
    `asyncio.get_event_loop()` is not available. `asyncio.run()` is safe there;
    if a running loop exists, schedule the coroutine on it. Synchronous mocks in
    tests are accepted as already-completed sends.
    """
    result = send_verification_email(email, token)
    if not inspect.isawaitable(result):
        return

    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(result)
    else:
        running_loop.create_task(result)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_PER_KEY)
def register(request: Request, body: UserCreate, db: Session = Depends(get_db)):
    """Register a new user with email/password. Creates inactive user and sends verification email."""
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Generate UUID4 verification token
    token = str(uuid.uuid4())

    try:
        user = User(
            email=body.email,
            full_name=body.full_name.strip() if body.full_name else None,
            hashed_password=hash_password(body.password),
            is_active=False,
            email_verification_token=token,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    logger.info(
        "User registration initiated",
        extra={
            "auth_method": "register",
            "user_id": user.id,
            "email": user.email,
            "email_verification_sent": True,
        },
    )

    # Send verification email. SMTP failure is logged by the email service and is
    # not surfaced to the client because the account was created successfully.
    try:
        _dispatch_verification_email(user.email, token)
    except Exception as exc:
        logger.error(
            "SMTP failure during registration email for user %s: %s",
            user.id,
            exc,
            extra={
                "auth_method": "register",
                "user_id": user.id,
                "email": user.email,
                "smtp_error": str(exc),
            },
        )

    return UserResponse.model_validate(user)


@router.get("/verify-email", response_model=EmailVerifyResponse)
def verify_email(request: Request, token: str, db: Session = Depends(get_db)):
    """Verify email address using the token from the verification email.

    Returns {valid: true} on success, or {valid: false, error: 'invalid'|'expired'|'already_verified'}.
    """
    user = db.query(User).filter(User.email_verification_token == token).first()

    if not user:
        logger.info(
            "Email verification failed: invalid token",
            extra={
                "endpoint": "verify_email",
                "verification_status": "invalid_token",
                "token_provided": bool(token),
            },
        )
        return EmailVerifyResponse(valid=False, error="invalid")

    # Check if already verified
    if user.email_verified_at is not None:
        logger.info(
            "Email verification failed: already verified",
            extra={
                "endpoint": "verify_email",
                "user_id": user.id,
                "email": user.email,
                "verification_status": "already_verified",
            },
        )
        return EmailVerifyResponse(valid=False, error="already_verified", email=user.email)

    # Check expiry (24 hours from user creation, roughly)
    # For accurate expiry, we'd need a separate token_expiry column.
    # Using created_at as a proxy for when the token was generated.
    token_age = _token_age_seconds(user.created_at)
    TOKEN_EXPIRY_SECONDS = 24 * 60 * 60  # 24 hours

    if token_age > TOKEN_EXPIRY_SECONDS:
        logger.info(
            "Email verification failed: token expired",
            extra={
                "endpoint": "verify_email",
                "user_id": user.id,
                "email": user.email,
                "verification_status": "token_expired",
                "token_age_seconds": token_age,
            },
        )
        return EmailVerifyResponse(valid=False, error="expired", email=user.email)

    # Activate user and clear token
    user.is_active = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.email_verification_token = None
    db.commit()

    logger.info(
        "Email verified successfully",
        extra={
            "endpoint": "verify_email",
            "user_id": user.id,
            "email": user.email,
            "verification_status": "verified",
        },
    )

    return EmailVerifyResponse(valid=True)


@router.post("/resend-verification", response_model=ResendVerificationResponse, status_code=status.HTTP_200_OK)
@limiter.limit(RATE_LIMIT_PER_KEY)
def resend_verification(request: Request, body: ResendVerificationRequest, db: Session = Depends(get_db)):
    """Resend verification email for an unverified user. Enforces 60s cooldown per email address."""
    email = body.email.lower().strip()

    # Rate limit check: 60s cooldown per email
    now = datetime.now(timezone.utc).timestamp()
    last_sent = _resend_last_sent.get(email)
    if last_sent is not None and (now - last_sent) < RESEND_COOLDOWN_SECONDS:
        remaining = int(RESEND_COOLDOWN_SECONDS - (now - last_sent))
        logger.info(
            "Resend verification rate limited",
            extra={
                "endpoint": "resend_verification",
                "email": email,
                "rate_limit_status": "exceeded",
                "retry_after_seconds": remaining,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {remaining} seconds before requesting another verification email.",
        )

    user = db.query(User).filter(User.email == email).first()

    if not user:
        # Don't reveal whether email exists — return success anyway
        logger.info(
            "Resend verification for unknown email",
            extra={
                "endpoint": "resend_verification",
                "email": email,
                "user_found": False,
            },
        )
        return ResendVerificationResponse(message="If that email is registered and unverified, a verification email has been sent.")

    # Only send for inactive (unverified) users
    if user.is_active and user.email_verified_at is not None:
        logger.info(
            "Resend verification for already-verified email",
            extra={
                "endpoint": "resend_verification",
                "user_id": user.id,
                "email": email,
                "user_status": "already_verified",
            },
        )
        # Don't reveal that email is already verified
        return ResendVerificationResponse(message="If that email is registered and unverified, a verification email has been sent.")

    # Generate new token
    new_token = str(uuid.uuid4())
    user.email_verification_token = new_token
    db.commit()

    # Update rate limit tracker
    _resend_last_sent[email] = now

    # Send verification email. SMTP failure is logged but NOT surfaced to client.
    try:
        _dispatch_verification_email(user.email, new_token)
    except Exception as exc:
        logger.error(
            "SMTP failure during resend verification for user %s: %s",
            user.id,
            exc,
            extra={
                "endpoint": "resend_verification",
                "user_id": user.id,
                "email": user.email,
                "smtp_error": str(exc),
            },
        )

    logger.info(
        "Verification email resent",
        extra={
            "endpoint": "resend_verification",
            "user_id": user.id,
            "email": email,
        },
    )

    return ResendVerificationResponse(message="If that email is registered and unverified, a verification email has been sent.")


@router.post("/login")
@limiter.limit(RATE_LIMIT_PER_KEY)
def login(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """Authenticate with email/password and return a JWT access token.

    Also sets a HttpOnly session cookie for browser-based authentication.
    The cookie is configured with:
    - HttpOnly: Prevents XSS from stealing the token
    - Secure: Only sent over HTTPS in production
    - SameSite=lax: CSRF protection while allowing navigation
    """
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        logger.warning(
            "Login failed: invalid credentials",
            extra={
                "auth_method": "login",
                "reason": "invalid_credentials",
                "email": form_data.username,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        logger.warning(
            "Login failed: inactive user",
            extra={
                "auth_method": "login",
                "reason": "inactive_user",
                "email": form_data.username,
                "user_id": user.id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email is not verified",
        )

    access_token = create_access_token(
        data={"sub": user.email, "role": user.role.value if hasattr(user.role, "value") else user.role},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    logger.info(
        "User logged in",
        extra={
            "auth_method": "jwt",
            "user_id": user.id,
            "role": user.role.value if hasattr(user.role, "value") else user.role,
        },
    )

    # Set HttpOnly session cookie for browser-based authentication
    # Secure flag only in production (HTTPS required)
    is_production = ENVIRONMENT == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        max_age=SESSION_COOKIE_MAX_AGE,
        httponly=True,
        secure=is_production,
        samesite="lax",
        # Don't set domain - let the browser use the current domain
        # This allows the cookie to work correctly across subdomains if needed
    )

    return Token(access_token=access_token, token_type="bearer")


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_PER_KEY)
def create_api_key(request: Request, body: ApiKeyCreate, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Create a new API key for the current user. Returns raw key once."""
    raw_key = secrets.token_urlsafe(32)
    key_hash = hash_api_key(raw_key)

    api_key = ApiKey(
        user_id=current_user.id,
        key_hash=key_hash,
        name=body.name,
    )
    db.add(api_key)
    db.commit()
    db.refresh(api_key)

    logger.info(
        "API key created",
        extra={
            "auth_method": "jwt",
            "user_id": current_user.id,
        },
    )

    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        raw_key=raw_key,
        created_at=api_key.created_at,
    )


@router.get("/api-keys")
@limiter.limit(RATE_LIMIT_PER_KEY)
def list_api_keys(request: Request, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """List all active API keys for the current user (without raw key)."""
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.user_id == current_user.id, ApiKey.is_active == True)
        .all()
    )

    return [
        ApiKeyResponse(
            id=k.id,
            name=k.name,
            raw_key=None,
            created_at=k.created_at,
        )
        for k in keys
    ]


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(RATE_LIMIT_PER_KEY)
def delete_api_key(
    request: Request,
    key_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Soft-delete an API key owned by the current user."""
    api_key = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.user_id == current_user.id, ApiKey.is_active == True)
        .first()
    )

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    api_key.is_active = False
    db.commit()

    logger.info(
        "API key deleted",
        extra={
            "auth_method": "jwt",
            "user_id": current_user.id,
            "key_id": key_id,
        },
    )


@router.get("/me")
@limiter.limit(RATE_LIMIT_PER_KEY)
def get_me(request: Request, current_user: User = Depends(get_current_active_user)):
    """Get current user profile (JWT auth)."""
    return UserResponse.model_validate(current_user)


@router.get("/profile")
@limiter.limit(RATE_LIMIT_PER_KEY)
def get_profile_api_key(request: Request, current_user: User = Depends(require_api_key)):
    """Get current user profile (API key auth)."""
    return UserResponse.model_validate(current_user)


@router.post("/logout")
@limiter.limit(RATE_LIMIT_PER_KEY)
def logout(request: Request, response: Response):
    """Clear the session cookie and log out the user.

    Returns 200 even if no session exists (idempotent).
    """
    logger.info(
        "User logged out",
        extra={
            "auth_method": "logout",
        },
    )

    # Clear the session cookie
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite="lax",
    )

    return {"message": "Logged out successfully"}