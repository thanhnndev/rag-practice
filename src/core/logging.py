"""Structured JSON logging configuration with request_id contextvars.

Provides setup_logging() called from main.py lifespan to configure structlog
with JSON rendering, contextvars support, and request-level context binding.
"""
import logging
import os
import sys
import json
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import structlog

# ContextVars for request-level context binding.
# These are set by RequestIDMiddleware and auth middleware.
request_id_var: ContextVar[str] = ContextVar("request_id", default="")
user_id_var: ContextVar[str] = ContextVar("user_id", default="")


class RequestIDFilter(logging.Filter):
    """Logging filter that injects request_id from contextvars into LogRecord.

    Ensures the standard logging module can access request_id even when
    structlog contextvars are in use.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        record.user_id = user_id_var.get() or "-"
        return True


def merge_custom_contextvars(logger: Any, method_name: str, event_dict: dict) -> dict:
    """Structlog processor that reads custom ContextVars and merges them into the event dict.

    Unlike merge_contextvars (which reads structlog's own contextvar store),
    this reads from our standalone ContextVars (request_id_var, user_id_var)
    that are set directly by middleware.
    """
    rid = request_id_var.get()
    if rid:
        event_dict["request_id"] = rid
    uid = user_id_var.get()
    if uid:
        event_dict["user_id"] = uid
    return event_dict


class SharedRotatingFileHandler(RotatingFileHandler):
    """Keep writing when Windows refuses to rename a log another process holds open."""

    def doRollover(self) -> None:
        try:
            super().doRollover()
        except PermissionError:
            if self.stream is None:
                self.stream = self._open()


def setup_logging(level: str = "INFO") -> None:
    """Configure structlog with JSON rendering and contextvars support.

    Call this once from the main.py lifespan before any request handling.
    Configures both structlog and the standard logging module so that
    third-party libraries (uvicorn, sqlalchemy, slowapi) also produce
    structured JSON output.

    Args:
        level: Minimum log level (default: "INFO").
    """
    # Shared processors for structlog pipeline
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    # Configure structlog
    structlog.configure(
        processors=shared_processors
        + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.NOTSET),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Configure standard library logging to also use JSON formatter
    # so that uvicorn, sqlalchemy, etc. produce structured output
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Redirected Windows consoles default to cp1252, which cannot encode Vietnamese.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)
    handler.addFilter(RequestIDFilter())

    # JSON formatter for standard logging
    class JSONLogFormatter(logging.Formatter):
        """Format standard library log records as JSON."""

        def format(self, record: logging.LogRecord) -> str:
            log_entry = {
                "timestamp": self.formatTime(record, self.datefmt),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "request_id": getattr(record, "request_id", "-"),
                "user_id": getattr(record, "user_id", "-"),
            }
            if record.exc_info and record.exc_info[0] is not None:
                log_entry["exception"] = self.formatException(record.exc_info)
            return json.dumps(log_entry, ensure_ascii=False)

    handler.setFormatter(JSONLogFormatter())

    # Configure root logger sparingly
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        root_logger.addHandler(handler)
    root_logger.setLevel(log_level)

    # Add RotatingFileHandler writing JSONL to .logs/app.jsonl (10MB × 5 backups)
    # Wrap in try/except so stdout-only logging is the fallback on failure
    try:
        logs_dir = Path(os.getenv("LOG_DIR") or Path(__file__).parent.parent.parent / ".logs")
        logs_dir.mkdir(exist_ok=True)
        if not any(isinstance(h, SharedRotatingFileHandler) for h in root_logger.handlers):
            file_handler = SharedRotatingFileHandler(
                logs_dir / "app.jsonl",
                maxBytes=10_000_000,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(log_level)
            file_handler.setFormatter(JSONLogFormatter())
            root_logger.addHandler(file_handler)
    except Exception:
        pass  # Fallback: stdout-only logging

    # Configure framework loggers to use our handler without clearing existing ones
    for logger_name in ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
        lib_logger = logging.getLogger(logger_name)
        # Check if our handler is already added to avoid duplicates
        if not any(isinstance(h, type(handler)) for h in lib_logger.handlers):
            lib_logger.addHandler(handler)
        lib_logger.propagate = False
        lib_logger.setLevel(log_level)


def get_logger(**kwargs: Any) -> structlog.stdlib.BoundLogger:
    """Get a structlog logger, optionally pre-bound with context.

    Usage:
        log = get_logger(component="auth")
        log.info("user_logged_in", user_id=42)

    For request-scoped logging, bind contextvars instead:
        request_id_var.set("req-123")
        user_id_var.set("user-42")
        get_logger().info("request_started")
    """
    return structlog.get_logger(**kwargs)
