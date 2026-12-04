"""Langfuse tracing tests — verifies @observe decorators, graceful degradation, and config.

These tests use source-level pattern checks (not runtime imports) because the
numpy C-extension reload constraint prevents runtime module reloading tests.
"""

import ast
import os
import sys
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


class TestLangfuseConfigLoads(unittest.TestCase):
    """Verify Langfuse env vars are parsed from config."""

    def test_langfuse_env_vars_exist(self):
        from src.core.config import (
            LANGFUSE_PUBLIC_KEY,
            LANGFUSE_SECRET_KEY,
            LANGFUSE_HOST,
            LANGFUSE_ENABLED,
            LANGFUSE_PROJECT,
        )
        # All should be defined (empty strings when not set)
        self.assertIsInstance(LANGFUSE_PUBLIC_KEY, str)
        self.assertIsInstance(LANGFUSE_SECRET_KEY, str)
        self.assertIsInstance(LANGFUSE_HOST, str)
        self.assertIsInstance(LANGFUSE_ENABLED, bool)
        self.assertIsInstance(LANGFUSE_PROJECT, str)

    def test_langfuse_disabled_when_no_keys(self):
        """LANGFUSE_ENABLED should be False when env vars are unset."""
        from src.core.config import LANGFUSE_ENABLED
        # In test env, these should not be set → disabled
        self.assertFalse(LANGFUSE_ENABLED)


class TestObserveDecoratorPresence(unittest.TestCase):
    """Verify @observe decorators are present on key functions across modules."""

    def _has_observe_decorator(self, filepath: pathlib.Path, function_name: str) -> bool:
        """Check if a function has an @observe decorator in its AST."""
        source = filepath.read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
                for decorator in node.decorator_list:
                    # Handle @observe() and @observe
                    if isinstance(decorator, ast.Call):
                        if isinstance(decorator.func, ast.Name) and decorator.func.id == "observe":
                            return True
                    elif isinstance(decorator, ast.Name) and decorator.id == "observe":
                        return True
        return False

    def test_agent_run_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "agent" / "agent.py", "run"))

    def test_agent_run_stream_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "agent" / "agent.py", "run_stream"))

    def test_search_legal_knowledge_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "agent" / "tools.py", "async_search_legal_knowledge"))

    def test_execute_tool_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "agent" / "tools.py", "execute_tool"))

    def test_async_execute_tool_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "agent" / "tools.py", "async_execute_tool"))

    def test_retrieve_with_config_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "graphrag" / "retriever.py", "retrieve_with_config"))

    def test_graph_search_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "graphrag" / "retriever.py", "_graph_search_async"))

    def test_retrieve_async_has_observe(self):
        self.assertTrue(self._has_observe_decorator(SRC / "search" / "engine.py", "retrieve_async"))


class TestGracefulDegradation(unittest.TestCase):
    """Verify graceful degradation when langfuse is not installed."""

    def test_no_hard_langsmith_import(self):
        """No file should have hard (non-try/except) langsmith imports that would crash."""
        for filepath in [
            SRC / "agent" / "agent.py",
            SRC / "agent" / "streaming.py",
            SRC / "agent" / "tools.py",
            SRC / "search" / "engine.py",
            SRC / "graphrag" / "retriever.py",
            SRC / "api" / "chat_router.py",
        ]:
            source = filepath.read_text()
            # Should not have bare 'from langsmith import' outside try/except
            # (try/except ImportError pattern is fine)
            self.assertNotIn("from langsmith import", source,
                f"{filepath} still has langsmith import")

    def test_langfuse_import_in_try_except(self):
        """All langfuse imports should be wrapped in try/except ImportError."""
        for filepath in [
            SRC / "agent" / "agent.py",
            SRC / "agent" / "streaming.py",
            SRC / "agent" / "tools.py",
            SRC / "search" / "engine.py",
            SRC / "graphrag" / "retriever.py",
            SRC / "api" / "chat_router.py",
        ]:
            source = filepath.read_text()
            if "langfuse" in source:
                self.assertIn("try:", source,
                    f"{filepath}: langfuse import should be in try/except block")
                self.assertIn("except ImportError:", source,
                    f"{filepath}: langfuse import should have ImportError handler")

    def test_modules_import_without_langfuse(self):
        """All modules should import cleanly even when langfuse is not installed."""
        # This test verifies the no-op fallback works
        # We test by checking the import pattern in source
        for filepath in [
            SRC / "agent" / "agent.py",
            SRC / "agent" / "streaming.py",
            SRC / "agent" / "tools.py",
        ]:
            source = filepath.read_text()
            # Should have no-op decorator fallback
            self.assertIn("def decorator(fn):", source,
                f"{filepath}: should have no-op decorator fallback")


class TestLangfuseConfigVars(unittest.TestCase):
    """Verify .env.example documents Langfuse vars."""

    def test_env_example_has_langfuse_vars(self):
        env_example = ROOT / ".env.example"
        source = env_example.read_text()
        self.assertIn("LANGFUSE_PUBLIC_KEY", source)
        self.assertIn("LANGFUSE_SECRET_KEY", source)
        self.assertIn("LANGFUSE_HOST", source)
        self.assertIn("LANGFUSE_PROJECT", source)


if __name__ == "__main__":
    unittest.main()
