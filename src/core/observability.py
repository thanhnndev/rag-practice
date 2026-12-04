"""Centralized LangSmith Observability and Fallback Configuration.

Provides initialization for LangSmith tracing environment variables and 
safe decorators that fall back to standard execution if tracing is disabled
or the langsmith package is missing.
"""
import os
import inspect
from functools import wraps
from src.core import config
from src.core.logging import get_logger

logger = get_logger(component="observability")

# Safely attempt to import the actual traceable decorator from LangSmith
try:
    from langsmith import traceable
    LANGSMITH_AVAILABLE = True
except ImportError:
    LANGSMITH_AVAILABLE = False
    traceable = None


def init_observability() -> None:
    """Initialize LangSmith observability environment variables.
    
    Sets the required ecosystem environment variables if tracing is enabled
    and a valid API key is supplied. Otherwise, explicitly disables tracing
    to guarantee zero overhead.
    """
    if config.LANGCHAIN_TRACING_V2:
        if not config.LANGCHAIN_API_KEY:
            logger.warning(
                "langsmith_api_key_missing",
                message="LANGCHAIN_TRACING_V2 is enabled but LANGCHAIN_API_KEY is empty. Tracing will be deactivated."
            )
            os.environ["LANGCHAIN_TRACING_V2"] = "false"
            return
            
        if not LANGSMITH_AVAILABLE:
            logger.warning(
                "langsmith_package_missing",
                message="LANGCHAIN_TRACING_V2 is enabled but 'langsmith' package is not installed. Tracing will be deactivated."
            )
            os.environ["LANGCHAIN_TRACING_V2"] = "false"
            return

        # Export standard environment variables for LangSmith SDK's automatic detection
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_ENDPOINT"] = config.LANGCHAIN_ENDPOINT
        os.environ["LANGCHAIN_API_KEY"] = config.LANGCHAIN_API_KEY
        os.environ["LANGCHAIN_PROJECT"] = config.LANGCHAIN_PROJECT
        
        logger.info(
            "langsmith_tracing_enabled",
            project=config.LANGCHAIN_PROJECT,
            endpoint=config.LANGCHAIN_ENDPOINT
        )
    else:
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        logger.debug("langsmith_tracing_disabled")


def safe_traceable(name: str = None, **trace_kwargs):
    """Decorator that wraps a function with LangSmith's @traceable if enabled.
    
    If LangSmith is unavailable or deactivated in config, it falls back
    gracefully to a zero-overhead no-op decorator. Supports both sync and
    async target functions.
    """
    def decorator(func):
        if LANGSMITH_AVAILABLE and config.LANGCHAIN_TRACING_V2:
            return traceable(name=name, **trace_kwargs)(func)
        else:
            # Zero-overhead fallback decorator
            if inspect.iscoroutinefunction(func):
                @wraps(func)
                async def async_wrapper(*args, **kwargs):
                    return await func(*args, **kwargs)
                return async_wrapper
            else:
                @wraps(func)
                def sync_wrapper(*args, **kwargs):
                    return func(*args, **kwargs)
                return sync_wrapper
            
    return decorator
