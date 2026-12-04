"""Rate limiting middleware using SlowAPI with per-key identity extraction."""
import logging
import hashlib

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.core.config import RATE_LIMIT_PER_KEY, RATE_LIMIT_GLOBAL

logger = logging.getLogger(__name__)


def extract_identity(request: Request) -> str:
    """Extract rate-limit identity from the Authorization header.

    - If header is ``Bearer <token>``, returns a **hashed** form of the token
      as the key identity (prevents logging raw tokens).
    - Falls back to IP-based identification for anonymous requests.
    """
    auth_header = request.headers.get("Authorization", "")

    if auth_header.startswith("Bearer ") and len(auth_header) > 7:
        raw_token = auth_header[7:]
        # Hash the token so we never log or store raw tokens in rate-limit keys
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()[:16]
        return f"key:{token_hash}"

    # Anonymous: fall back to IP-based limiting
    ip = get_remote_address(request)
    logger.debug(
        "Rate-limit identity fell back to IP (no valid Bearer token)",
        extra={"ip": ip},
    )
    return f"ip:{ip}"


limiter = Limiter(
    key_func=extract_identity,
    default_limits=[RATE_LIMIT_PER_KEY],
    application_limits=[RATE_LIMIT_GLOBAL],
    headers_enabled=False,
    strategy="fixed-window",
)
