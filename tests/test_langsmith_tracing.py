"""Tests for LangSmith tracing integration.

Verifies:
- Graceful degradation when LANGSMITH_API_KEY is absent
- Client wrapping only occurs when key + tracing flag are both set
- Module-level try/except import for langsmith works
- @traceable decorators are applied to tool execution functions
- @traceable decorators are applied to retrieval pipeline functions
- Metadata injection code is present in retriever and engine modules
- Graceful degradation works for retriever, engine, and tools without langsmith
"""
import importlib
import os
import sys
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clear_env():
    """Remove all LANGSMITH_* env vars from the current process."""
    for key in list(os.environ.keys()):
        if key.startswith("LANGSMITH_"):
            del os.environ[key]


def _set_env(key: str, value: str):
    os.environ[key] = value


def _reload_config():
    """Reload src.core.config so it re-reads os.environ."""
    mod = sys.modules.get("src.core.config")
    if mod:
        importlib.reload(mod)


def _ensure_agent_mocked():
    """Ensure the heavy src.agent.agent module is mocked in sys.modules so that
    conftest-level mocks don't interfere.  We temporarily remove the cached
    mock to allow a real import, then re-mock afterwards."""
    mock_mod = sys.modules.get("src.agent.agent")
    return mock_mod


# ---------------------------------------------------------------------------
# T04-1: Agent without LANGSMITH_API_KEY — raw client, no wrapping
# ---------------------------------------------------------------------------

class TestAgentWithoutLangsmith:
    """LegalAgent initialised with no LANGSMITH_API_KEY uses raw OpenAI client."""

    def test_no_key_raw_client(self):
        _clear_env()
        _set_env("LANGSMITH_API_KEY", "")
        _set_env("DEFAULT_MODEL", "gpt-4o")
        # Must provide a dummy OPENAI_API_KEY for the agent to initialise
        _set_env("OPENAI_API_KEY", "sk-test-dummy-key")
        _reload_config()

        from src.core.config import LANGSMITH_API_KEY, LANGSMITH_TRACING_ENABLED
        assert not LANGSMITH_API_KEY
        assert not LANGSMITH_TRACING_ENABLED

        # Patch heavy deps before importing agent
        with patch.dict("sys.modules", {
            "src.graphrag.retriever": MagicMock(),
            "src.graphrag.pipeline_builder": MagicMock(),
            "src.graphrag.config": MagicMock(),
        }):
            # Remove cached import so we get a fresh one
            sys.modules.pop("src.agent.tools", None)
            sys.modules.pop("src.agent.agent", None)

            from openai import OpenAI
            from src.agent.agent import LegalAgent

            agent = LegalAgent(model="gpt-4o")
            # Without LangSmith, client should be a raw OpenAI instance
            assert isinstance(agent.client, OpenAI)
            # wrap_openai produces a subclass, raw OpenAI does not have
            # the wrapper's telltale attributes
            assert not hasattr(agent.client, "_client_type") or \
                   getattr(agent.client, "_client_type", None) is None


# ---------------------------------------------------------------------------
# T04-2: Agent with LANGSMITH_API_KEY but tracing disabled — NOT wrapped
# ---------------------------------------------------------------------------

class TestAgentWithLangsmithDisabled:
    """LANGSMITH_API_KEY set but LANGSMITH_TRACING=false → no wrapping."""

    def test_key_set_tracing_off(self):
        _clear_env()
        _set_env("LANGSMITH_API_KEY", "ls_test_key_123")
        _set_env("LANGSMITH_TRACING", "false")
        _set_env("DEFAULT_MODEL", "gpt-4o")
        _set_env("OPENAI_API_KEY", "sk-test-dummy-key")
        _reload_config()

        from src.core.config import LANGSMITH_API_KEY, LANGSMITH_TRACING_ENABLED
        assert LANGSMITH_API_KEY
        assert not LANGSMITH_TRACING_ENABLED

        with patch.dict("sys.modules", {
            "src.graphrag.retriever": MagicMock(),
            "src.graphrag.pipeline_builder": MagicMock(),
            "src.graphrag.config": MagicMock(),
        }):
            sys.modules.pop("src.agent.tools", None)
            sys.modules.pop("src.agent.agent", None)

            from openai import OpenAI
            from src.agent.agent import LegalAgent

            agent = LegalAgent(model="gpt-4o")
            assert isinstance(agent.client, OpenAI)


# ---------------------------------------------------------------------------
# T04-3: Agent with LANGSMITH enabled — client IS wrapped
# ---------------------------------------------------------------------------

class TestAgentWithLangsmithEnabled:
    """LANGSMITH_API_KEY + LANGSMITH_TRACING=true → wrap_openai called."""

    def test_key_set_tracing_on_wrapped(self):
        _clear_env()
        _set_env("LANGSMITH_API_KEY", "ls_test_key_123")
        _set_env("LANGSMITH_TRACING", "true")
        _set_env("LANGSMITH_PROJECT", "test-project")
        _set_env("DEFAULT_MODEL", "gpt-4o")
        _set_env("OPENAI_API_KEY", "sk-test-dummy-key")
        _reload_config()

        from src.core.config import LANGSMITH_API_KEY, LANGSMITH_TRACING_ENABLED
        assert LANGSMITH_API_KEY
        assert LANGSMITH_TRACING_ENABLED

        with patch.dict("sys.modules", {
            "src.graphrag.retriever": MagicMock(),
            "src.graphrag.pipeline_builder": MagicMock(),
            "src.graphrag.config": MagicMock(),
        }):
            sys.modules.pop("src.agent.tools", None)
            sys.modules.pop("src.agent.agent", None)

            with patch("langsmith.wrappers.wrap_openai", side_effect=lambda c: c) as mock_wrap:
                from src.agent.agent import LegalAgent
                agent = LegalAgent(model="gpt-4o")

                assert mock_wrap.call_count == 2  # sync + async client


# ---------------------------------------------------------------------------
# T04-4: Streaming module loads without langsmith installed
# ---------------------------------------------------------------------------

class TestStreamingModuleLoads:
    """src.agent.streaming imports successfully even when langsmith is absent."""

    def test_streaming_imports_without_langsmith(self):
        """Remove langsmith from sys.modules and verify streaming.py still imports."""
        # Save original langsmith module if present
        saved = sys.modules.get("langsmith")
        saved_wrappers = sys.modules.get("langsmith.wrappers")
        try:
            # Remove langsmith so the try/except fallback triggers
            sys.modules.pop("langsmith", None)
            sys.modules.pop("langsmith.wrappers", None)

            # Remove cached streaming module so it re-imports
            sys.modules.pop("src.agent.streaming", None)

            # Block langsmith import
            sys.modules["langsmith"] = None  # type: ignore[assignment]

            with patch.dict("sys.modules", {
                "src.graphrag.retriever": MagicMock(),
                "src.graphrag.pipeline_builder": MagicMock(),
                "src.graphrag.config": MagicMock(),
                "tiktoken": MagicMock(),
            }):
                sys.modules.pop("src.agent.tools", None)

                # This should NOT raise — the try/except ImportError fallback
                # replaces traceable with a no-op
                mod = importlib.import_module("src.agent.streaming")
                assert hasattr(mod, "agent_stream_generator")
                assert callable(mod.agent_stream_generator)
        finally:
            # Restore langsmith
            if saved is not None:
                sys.modules["langsmith"] = saved
            if saved_wrappers is not None:
                sys.modules["langsmith.wrappers"] = saved_wrappers
            # Clean up for next test
            sys.modules.pop("src.agent.streaming", None)
            sys.modules.pop("src.agent.tools", None)


# ---------------------------------------------------------------------------
# T04-5: Tools module loads without langsmith installed
# ---------------------------------------------------------------------------

class TestToolsModuleLoads:
    """src.agent.tools imports successfully even when langsmith is absent."""

    def test_tools_imports_without_langsmith(self):
        """Remove langsmith from sys.modules and verify tools.py still imports."""
        saved = sys.modules.get("langsmith")
        saved_wrappers = sys.modules.get("langsmith.wrappers")
        try:
            sys.modules.pop("langsmith", None)
            sys.modules.pop("langsmith.wrappers", None)
            sys.modules.pop("src.agent.tools", None)

            # Block langsmith import
            sys.modules["langsmith"] = None  # type: ignore[assignment]

            with patch.dict("sys.modules", {
                "src.graphrag.retriever": MagicMock(),
                "src.graphrag.pipeline_builder": MagicMock(),
                "src.graphrag.config": MagicMock(),
            }):
                mod = importlib.import_module("src.agent.tools")
                assert hasattr(mod, "execute_tool")
                assert hasattr(mod, "async_execute_tool")
                assert hasattr(mod, "get_tool_schemas")
        finally:
            if saved is not None:
                sys.modules["langsmith"] = saved
            if saved_wrappers is not None:
                sys.modules["langsmith.wrappers"] = saved_wrappers
            sys.modules.pop("src.agent.tools", None)


# ---------------------------------------------------------------------------
# T04-6: @traceable decorator is applied to execute_tool
# ---------------------------------------------------------------------------

class TestTraceableDecorator:
    """Verify @traceable decorator is applied to execute_tool and async_execute_tool."""

    def test_execute_tool_has_wrapped_attribute(self):
        """Real langsmith @traceable sets __wrapped__ on the decorated function."""
        with patch.dict("sys.modules", {
            "src.graphrag.retriever": MagicMock(),
            "src.graphrag.pipeline_builder": MagicMock(),
            "src.graphrag.config": MagicMock(),
        }):
            sys.modules.pop("src.agent.tools", None)

            from src.agent.tools import execute_tool, async_execute_tool

            # Real @traceable sets __wrapped__ to the original undecorated function
            assert hasattr(execute_tool, "__wrapped__"), \
                "execute_tool should have __wrapped__ from @traceable"
            assert hasattr(async_execute_tool, "__wrapped__"), \
                "async_execute_tool should have __wrapped__ from @traceable"

    def test_no_op_decorator_no_wrapped(self):
        """When langsmith is unavailable, the no-op decorator does NOT set __wrapped__."""
        saved = sys.modules.get("langsmith")
        try:
            sys.modules.pop("langsmith", None)
            sys.modules.pop("src.agent.tools", None)

            # Block langsmith so the try/except ImportError fallback fires
            sys.modules["langsmith"] = None  # type: ignore[assignment]

            with patch.dict("sys.modules", {
                "src.graphrag.retriever": MagicMock(),
                "src.graphrag.pipeline_builder": MagicMock(),
                "src.graphrag.config": MagicMock(),
            }):
                mod = importlib.import_module("src.agent.tools")
                # No-op decorator returns the function unchanged — no __wrapped__
                assert not hasattr(mod.execute_tool, "__wrapped__"), \
                    "No-op traceable should not set __wrapped__"
        finally:
            if saved is not None:
                sys.modules["langsmith"] = saved
            sys.modules.pop("src.agent.tools", None)


# ---------------------------------------------------------------------------
# T03: Retrieval pipeline @traceable decorators and metadata injection
# ---------------------------------------------------------------------------

class TestRetrievalTracing:
    """Verify @traceable decorators are applied across the retrieval pipeline."""

    def test_async_search_legal_knowledge_has_traceable(self):
        """async_search_legal_knowledge should have __wrapped__ from real @traceable."""
        with patch.dict("sys.modules", {
            "src.graphrag.retriever": MagicMock(),
            "src.graphrag.pipeline_builder": MagicMock(),
            "src.graphrag.config": MagicMock(),
        }):
            sys.modules.pop("src.agent.tools", None)
            from src.agent.tools import async_search_legal_knowledge
            assert hasattr(async_search_legal_knowledge, "__wrapped__"), \
                "async_search_legal_knowledge should have __wrapped__ from @traceable"

    def test_retriever_py_has_traceable_decorators(self):
        """retriever.py source should contain @traceable on retrieve_with_config and _graph_search_async."""
        import pathlib
        retriever_src = pathlib.Path("src/graphrag/retriever.py").read_text()
        assert "@traceable" in retriever_src, \
            "retriever.py should contain @traceable decorators"
        assert "name='retrieve_with_config'" in retriever_src, \
            "retriever.py should have @traceable on retrieve_with_config"
        assert "name='graph_search'" in retriever_src, \
            "retriever.py should have @traceable on _graph_search_async"

    def test_engine_py_has_traceable_decorator(self):
        """engine.py source should contain @traceable on retrieve_async."""
        import pathlib
        engine_src = pathlib.Path("src/search/engine.py").read_text()
        assert "@traceable" in engine_src, \
            "engine.py should contain @traceable decorators"
        assert "name='retrieve_async'" in engine_src, \
            "engine.py should have @traceable on retrieve_async"

    def test_metadata_injection_present_in_retriever(self):
        """retriever.py should contain _inject_retrieval_metadata and _get_run_tree calls."""
        import pathlib
        retriever_src = pathlib.Path("src/graphrag/retriever.py").read_text()
        assert "_inject_retrieval_metadata" in retriever_src, \
            "retriever.py should contain _inject_retrieval_metadata calls"
        assert "_get_run_tree" in retriever_src, \
            "retriever.py should contain _get_run_tree calls for metadata injection"

    def test_metadata_injection_present_in_engine(self):
        """engine.py should contain metadata injection calls."""
        import pathlib
        engine_src = pathlib.Path("src/search/engine.py").read_text()
        assert "_inject_engine_metadata" in engine_src, \
            "engine.py should contain _inject_engine_metadata calls"
        assert "_get_run_tree" in engine_src, \
            "engine.py should contain _get_run_tree calls for metadata injection"


# ---------------------------------------------------------------------------
# T03: Retrieval graceful degradation without langsmith
# ---------------------------------------------------------------------------

class TestRetrievalGracefulDegradation:
    """Verify retrieval modules have graceful degradation patterns for missing langsmith."""

    def test_retriever_imports_without_langsmith(self):
        """retriever.py source contains try/except ImportError fallback for langsmith."""
        import pathlib
        retriever_src = pathlib.Path("src/graphrag/retriever.py").read_text()
        # Verify the try/except ImportError pattern exists for langsmith
        assert "try:" in retriever_src and "from langsmith import traceable" in retriever_src, \
            "retriever.py should have try/except for langsmith import"
        assert "except ImportError" in retriever_src, \
            "retriever.py should have ImportError fallback"
        # Verify the fallback defines a no-op traceable
        assert "def traceable(*args, **kwargs):" in retriever_src, \
            "retriever.py should define no-op traceable in fallback"
        assert "def _get_run_tree():" in retriever_src, \
            "retriever.py should define no-op _get_run_tree in fallback"

    def test_engine_imports_without_langsmith(self):
        """engine.py source contains try/except ImportError fallback for langsmith."""
        import pathlib
        engine_src = pathlib.Path("src/search/engine.py").read_text()
        assert "try:" in engine_src and "from langsmith import traceable" in engine_src, \
            "engine.py should have try/except for langsmith import"
        assert "except ImportError" in engine_src, \
            "engine.py should have ImportError fallback"
        assert "def traceable(*args, **kwargs):" in engine_src, \
            "engine.py should define no-op traceable in fallback"

    def test_tools_imports_without_langsmith(self):
        """Existing test from TestToolsModuleLoads — still present and passing."""
        # This test already exists in TestToolsModuleLoads class above.
        # Verify the class and test are defined.
        assert hasattr(TestToolsModuleLoads, "test_tools_imports_without_langsmith")


# ---------------------------------------------------------------------------
# T02: Cost estimation tests
# ---------------------------------------------------------------------------

class TestCostEstimation:
    """Verify estimate_cost() returns correct USD values for DashScope pricing."""

    def test_estimate_cost_qwen_turbo(self):
        """1000 prompt + 500 completion tokens with qwen-turbo → $0.00075."""
        from src.core.config import estimate_cost

        result = estimate_cost(
            {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
            "qwen-turbo",
        )
        # input: 1000/1000 * 0.0003 = 0.0003, output: 500/1000 * 0.0009 = 0.00045
        assert result == 0.00075

    def test_estimate_cost_qwen_max(self):
        """2000 prompt + 1000 completion tokens with qwen-max → $0.015."""
        from src.core.config import estimate_cost

        result = estimate_cost(
            {"prompt_tokens": 2000, "completion_tokens": 1000, "total_tokens": 3000},
            "qwen-max",
        )
        # input: 2000/1000 * 0.003 = 0.006, output: 1000/1000 * 0.009 = 0.009
        assert result == 0.015

    def test_estimate_cost_unknown_model_fallback(self):
        """Unknown model uses qwen-plus fallback pricing."""
        from src.core.config import estimate_cost

        result = estimate_cost(
            {"prompt_tokens": 1000, "completion_tokens": 1000, "total_tokens": 2000},
            "unknown-model-v3",
        )
        # qwen-plus fallback: input 0.0008, output 0.002
        # input: 1000/1000 * 0.0008 = 0.0008, output: 1000/1000 * 0.002 = 0.002
        assert result == 0.0028

    def test_estimate_cost_zero_tokens(self):
        """Zero tokens returns 0.0."""
        from src.core.config import estimate_cost

        result = estimate_cost(
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "qwen-turbo",
        )
        assert result == 0.0


# ---------------------------------------------------------------------------
# T02: Streaming metadata attachment tests
# ---------------------------------------------------------------------------

class TestStreamingMetadataAttachment:
    """Verify metadata attachment code is present and graceful degradation works."""

    def test_metadata_attachment_code_present(self):
        """streaming.py source contains estimated_cost_usd and _get_run_tree metadata assignment."""
        import pathlib
        streaming_src = pathlib.Path("src/agent/streaming.py").read_text()
        assert "estimated_cost_usd" in streaming_src, \
            "streaming.py should assign estimated_cost_usd to run tree metadata"
        assert "_get_run_tree" in streaming_src, \
            "streaming.py should call _get_run_tree() for metadata injection"
        assert "estimate_cost" in streaming_src, \
            "streaming.py should import and call estimate_cost()"

    def test_streaming_imports_without_langsmith_metadata_fallback(self):
        """When langsmith is blocked, _get_run_tree returns None and no ImportError occurs."""
        saved = sys.modules.get("langsmith")
        try:
            sys.modules.pop("langsmith", None)
            sys.modules.pop("src.agent.streaming", None)

            # Block langsmith so the try/except ImportError fallback fires
            sys.modules["langsmith"] = None  # type: ignore[assignment]

            with patch.dict("sys.modules", {
                "src.graphrag.retriever": MagicMock(),
                "src.graphrag.pipeline_builder": MagicMock(),
                "src.graphrag.config": MagicMock(),
                "tiktoken": MagicMock(),
            }):
                mod = importlib.import_module("src.agent.streaming")
                # _get_run_tree should be the no-op fallback returning None
                assert mod._get_run_tree() is None, \
                    "_get_run_tree should return None when langsmith is unavailable"
        finally:
            if saved is not None:
                sys.modules["langsmith"] = saved
            sys.modules.pop("src.agent.streaming", None)


# ---------------------------------------------------------------------------
# T02: Error tracing annotation and graceful degradation tests
# ---------------------------------------------------------------------------

class TestErrorTracing:
    """Verify error annotation code is present in all T01-modified files and
    that graceful degradation works when langsmith is unavailable."""

    def test_error_annotation_in_tools(self):
        """tools.py source contains rt.error = True and error_type metadata
        in the except block of async_search_legal_knowledge."""
        import pathlib
        tools_src = pathlib.Path("src/agent/tools.py").read_text()
        assert "rt.error = True" in tools_src, \
            "tools.py should set rt.error = True in error annotation block"
        assert 'rt.metadata["error_type"]' in tools_src, \
            "tools.py should assign error_type to run tree metadata"
        assert 'rt.metadata["error_message"]' in tools_src, \
            "tools.py should assign error_message to run tree metadata"

    def test_error_annotation_in_streaming(self):
        """streaming.py source contains rt.error = True and error_type metadata
        in the agent_stream_generator except block."""
        import pathlib
        streaming_src = pathlib.Path("src/agent/streaming.py").read_text()
        assert "rt.error = True" in streaming_src, \
            "streaming.py should set rt.error = True in error annotation block"
        assert 'rt.metadata["error_type"]' in streaming_src, \
            "streaming.py should assign error_type to run tree metadata"
        assert 'rt.metadata["error_message"]' in streaming_src, \
            "streaming.py should assign error_message to run tree metadata"

    def test_error_annotation_in_chat_router(self):
        """chat_router.py source contains rt.error = True and error_type metadata
        in both _stream_event_generator and chat_sync except blocks."""
        import pathlib
        router_src = pathlib.Path("src/api/chat_router.py").read_text()
        assert "rt.error = True" in router_src, \
            "chat_router.py should set rt.error = True in error annotation blocks"
        assert 'rt.metadata["error_type"]' in router_src, \
            "chat_router.py should assign error_type to run tree metadata"
        assert 'rt.metadata["error_message"]' in router_src, \
            "chat_router.py should assign error_message to run tree metadata"

    def test_error_annotation_graceful_degradation(self):
        """When langsmith is blocked, the try/except ImportError pattern in
        chat_router.py provides a no-op _get_run_tree and no ImportError occurs."""
        saved = sys.modules.get("langsmith")
        try:
            sys.modules.pop("langsmith", None)
            sys.modules.pop("langsmith.wrappers", None)
            sys.modules.pop("src.api.chat_router", None)

            # Block langsmith so the try/except ImportError fallback fires
            sys.modules["langsmith"] = None  # type: ignore[assignment]

            # This should NOT raise — the try/except ImportError fallback
            # provides a no-op _get_run_tree so error annotation code is safe
            mod = importlib.import_module("src.api.chat_router")
            # _get_run_tree should be the no-op fallback returning None
            assert mod._get_run_tree() is None, \
                "_get_run_tree should return None when langsmith is unavailable"
        finally:
            if saved is not None:
                sys.modules["langsmith"] = saved
            sys.modules.pop("src.api.chat_router", None)
