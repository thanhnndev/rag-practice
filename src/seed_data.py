"""Seed data script for first-run usability.

Creates a default admin user on first Docker startup if none exists.
Idempotent: safe to call on every startup.
"""
import os
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.logging import get_logger
from src.db.models import User, UserRole

logger = get_logger(component="seed")

SEED_ADMIN_EMAIL = os.getenv("SEED_ADMIN_EMAIL", "admin@vbpl.ai")


def _get_admin_password() -> str:
    """Get the admin password from environment variable.

    In production, the password MUST be set via SEED_ADMIN_PASSWORD env var.
    In development, falls back to a generated random password (logged as warning).

    Security: NEVER log any part of the password. This prevents credential leakage
    through log files, log aggregation systems, or log viewers that might be
    accessible to unauthorized personnel. Operators must securely store or retrieve
    the generated password through secure channels (e.g., secrets manager,
    secure environment injection).
    """
    password = os.getenv("SEED_ADMIN_PASSWORD")
    if password:
        return password

    # Development fallback - generate a random password
    import secrets
    fallback = secrets.token_urlsafe(12)

    # SECURITY FIX: Do NOT log any part of the password (including masked versions).
    # Even a prefix leak can significantly reduce password search space.
    # Log only that a fallback was used, so operators know to retrieve it securely.
    logger.warning(
        "seed_admin_password_fallback",
        detail=(
            "SEED_ADMIN_PASSWORD not set. A random admin password was generated "
            "for development. Store it securely - it cannot be recovered from logs. "
            "Set SEED_ADMIN_PASSWORD env var in production."
        ),
    )
    return fallback


def seed_admin_user(engine) -> None:
    """Create a default admin user if one does not already exist.

    Args:
        engine: A SQLAlchemy engine instance with the users table present.

    Logs `seed_admin_user_exists` if an admin is already present (idempotent
    skip). Logs `seed_admin_user_created` on successful creation. All
    exceptions are caught and logged — this is a non-fatal startup step.

    Note: Uses local import of hash_password to avoid circular imports.
    The import is local (inside the function) rather than at module level
    because main.py imports seed_admin_user, and auth depends on models.
    """
    try:
        # Local import to avoid circular dependency with src.core.auth
        # which imports from src.db.models
        from src.core.auth import hash_password

        with Session(engine) as session:
            existing_admin = session.execute(
                select(User).where(User.role == UserRole.admin)
            ).scalar_one_or_none()

            if existing_admin is not None:
                logger.info(
                    "seed_admin_user_exists",
                    email=existing_admin.email,
                )
                return

            new_admin = User(
                email=SEED_ADMIN_EMAIL,
                hashed_password=hash_password(_get_admin_password()),
                role=UserRole.admin,
                is_active=True,
            )
            session.add(new_admin)
            session.commit()

            logger.info(
                "seed_admin_user_created",
                email=SEED_ADMIN_EMAIL,
                user_id=new_admin.id,
            )
    except Exception as exc:
        logger.error(
            "seed_admin_user_failed",
            error=str(exc),
        )
