"""Authentication and authorization logic as composable FastAPI dependencies."""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
import bcrypt
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from src.core.config import JWT_SECRET_KEY, JWT_ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from src.db.database import get_db
from src.db.models import User, ApiKey, UserRole

logger = logging.getLogger(__name__)

# --- Password hashing (bcrypt via passlib) ---
# bcrypt only uses the first 72 bytes; bcrypt>=5 rejects longer input instead of truncating.
BCRYPT_MAX_BYTES = 72

# --- API key hashing (SHA-256 for high-entropy keys) ---
# bcrypt is designed for low-entropy passwords; API keys have 256+ bits
# of entropy from secrets.token_urlsafe(32), so SHA-256 is sufficient
# and enables O(1) database lookup via indexed column.
def hash_api_key(raw_key: str) -> str:
    """Hash an API key using SHA-256."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

# --- OAuth2 schemes ---
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
api_key_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login", scheme_name="api_key"
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8")[:BCRYPT_MAX_BYTES], bcrypt.gensalt()).decode("ascii")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8")[:BCRYPT_MAX_BYTES], hashed_password.encode("ascii"))
    except ValueError:
        return False


def create_access_token(
    data: dict, expires_delta: Optional[timedelta] = None
) -> str:
    """Create a JWT access token with sub, exp, and role claims."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def get_user_from_token(token: str, db: Session) -> User:
    """Decode a JWT and return the associated User from the database.

    Explicitly passes algorithms=[JWT_ALGORITHM] to jwt.decode to prevent
    alg=none attacks — never rely on jose defaults.
    """
    try:
        payload = jwt.decode(
            token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM]
        )
        email: Optional[str] = payload.get("sub")
        if email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing subject",
            )
    except JWTError as exc:
        logger.warning(
            "JWT decode failed: %s", exc,
            extra={"auth_method": "jwt", "reason": "invalid_token"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        ) from exc

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        logger.warning(
            "User not found for JWT subject",
            extra={"auth_method": "jwt", "reason": "user_not_found", "email": email},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: extract Bearer token and resolve to a User."""
    user = get_user_from_token(token, db)
    logger.info(
        "Authenticated user via JWT",
        extra={
            "auth_method": "jwt",
            "user_id": user.id,
            "role": user.role.value if isinstance(user.role, UserRole) else user.role,
        },
    )
    return user


def get_current_active_user(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> User:
    """FastAPI dependency: ensure the authenticated user is active."""
    if not current_user.is_active:
        logger.warning(
            "Inactive user attempted access",
            extra={
                "auth_method": "jwt",
                "user_id": current_user.id,
                "role": current_user.role.value if isinstance(current_user.role, UserRole) else current_user.role,
                "reason": "inactive",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user",
        )
    # Set user_id on request.state for AuditMiddleware
    request.state.user_id = current_user.id
    return current_user


def require_admin(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """FastAPI dependency: ensure the user has admin role."""
    role_value = current_user.role.value if isinstance(current_user.role, UserRole) else current_user.role
    if role_value != "admin":
        logger.warning(
            "Non-admin user attempted admin-only access",
            extra={
                "auth_method": "jwt",
                "user_id": current_user.id,
                "role": role_value,
                "reason": "insufficient_role",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


def require_api_key(
    request: Request,
    api_key: str = Depends(api_key_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: authenticate via API key sent as Bearer token.

    The raw API key is hashed with SHA-256 and looked up directly via
    the indexed key_hash column — O(1) instead of iterating all keys.
    Returns the associated User if a match is found and active.
    """
    key_hash = hash_api_key(api_key)
    matched_key = (
        db.query(ApiKey)
        .filter(ApiKey.key_hash == key_hash, ApiKey.is_active == True)
        .first()
    )

    if matched_key is None:
        logger.warning(
            "API key authentication failed",
            extra={"auth_method": "api_key", "reason": "invalid_token"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    user = matched_key.user
    if not user.is_active:
        logger.warning(
            "API key belongs to inactive user",
            extra={
                "auth_method": "api_key",
                "user_id": user.id,
                "reason": "inactive",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive",
        )

    logger.info(
        "Authenticated via API key",
        extra={
            "auth_method": "api_key",
            "user_id": user.id,
            "role": user.role.value if isinstance(user.role, UserRole) else user.role,
        },
    )
    return user
