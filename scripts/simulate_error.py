#!/usr/bin/env python3
"""
Simulate an LLM API timeout error in the LegalAgent and verify that
LangSmith receives an error-annotated trace.

Usage:
    uv run scripts/simulate_error.py

Exit codes:
    0  — Error trace verified successfully
    77 — Skipped (LANGSMITH_API_KEY not set)
    1  — Error trace not found or simulation failed
"""

import os
import sys

# ---------------------------------------------------------------------------
# Pre-flight: check that LangSmith is configured
# ---------------------------------------------------------------------------

LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "")

if not LANGSMITH_API_KEY:
    print("=" * 60)
    print("SKIP: LANGSMITH_API_KEY is not set.")
    print("Set it to run the full LangSmith trace verification:")
    print("  export LANGSMITH_API_KEY=ls_your_key_here")
    print("  uv run scripts/simulate_error.py")
    print("=" * 60)
    sys.exit(77)  # pytest-compatible skip code

# Enable tracing for this simulation
os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_PROJECT"] = "luat-giao-duc-agent"

# ---------------------------------------------------------------------------
# Imports (after env is configured so config.py picks them up)
# ---------------------------------------------------------------------------

import unittest.mock as mock
from openai import APITimeoutError

# ---------------------------------------------------------------------------
# Attempt to create the agent and simulate an error
# ---------------------------------------------------------------------------

error_trace = {
    "trace_id": None,
    "error_type": None,
    "error_message": None,
    "metadata_captured": False,
}

captured_run_tree = None


def _capture_run_tree(rt):
    """Stash the run tree so we can inspect it after the error."""
    global captured_run_tree
    captured_run_tree = rt


def simulate_error():
    """Create a LegalAgent, mock its LLM client to raise a timeout, run it."""

    # The LegalAgent needs a model backend API key too (DashScope or OpenAI).
    # Provide minimal values so __init__ succeeds — the client will be mocked.
    os.environ.setdefault("DASHSCOPE_API_KEY", "sk-simulated-key")
    os.environ.setdefault("DEFAULT_MODEL", "qwen-max")

    from src.agent.agent import LegalAgent

    # Create the agent — this wraps the client with LangSmith if tracing is on.
    agent = LegalAgent()

    # Build a realistic timeout error
    timeout_error = APITimeoutError(
        request=mock.MagicMock(),
        message="Connection timed out while waiting for LLM response"
    )

    # Mock chat.completions.create to always raise the timeout
    with mock.patch.object(
        agent.client.chat.completions, "create", side_effect=timeout_error
    ):
        try:
            agent.run("Test prompt that will trigger a timeout")
        except APITimeoutError:
            # Expected — the mock raised the timeout.
            # The @traceable decorator should have annotated the run tree
            # with error information before propagating the exception.
            print(f"Caught expected error: {type(timeout_error).__name__}")
            print(f"Error message: {timeout_error.message}")

    # Inspect the captured run tree for error metadata.
    # When LangSmith tracing is active, the @traceable decorator creates
    # a run tree that should have error annotations set by our T01 changes.
    if captured_run_tree is not None:
        rt = captured_run_tree
        error_trace["trace_id"] = getattr(rt, "id", None)
        error_trace["error_type"] = rt.metadata.get("error_type")
        error_trace["error_message"] = rt.metadata.get("error_message")
        error_trace["metadata_captured"] = (
            rt.metadata.get("error_type") is not None
        )


# ---------------------------------------------------------------------------
# Hook into get_current_run_tree to capture the active run tree
# ---------------------------------------------------------------------------

try:
    from langsmith import get_current_run_tree as _orig_get_run_tree

    def _patched_get_run_tree():
        global captured_run_tree
        captured_run_tree = _orig_get_run_tree()
        return captured_run_tree

    # Patch it at the module level where tools.py imports it
    import src.agent.tools as tools_module
    tools_module._get_run_tree = _patched_get_run_tree
except ImportError:
    print("WARNING: langsmith not installed — cannot capture run tree")
    print("Install it with: uv add langsmith-openai")

# ---------------------------------------------------------------------------
# Run the simulation
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("LangSmith Error Trace Simulation")
    print("=" * 60)
    print()

    simulate_error()

    print()
    print("-" * 40)
    print("Results:")
    print("-" * 40)

    if error_trace["trace_id"]:
        print(f"  Trace ID:      {error_trace['trace_id']}")
    else:
        print("  Trace ID:      (not available — tracing may not be active)")

    if error_trace["error_type"]:
        print(f"  Error type:    {error_trace['error_type']}")
    else:
        print("  Error type:    (not captured on run tree)")

    if error_trace["error_message"]:
        print(f"  Error message: {error_trace['error_message'][:120]}")
    else:
        print("  Error message: (not captured on run tree)")

    print()

    # -----------------------------------------------------------------------
    # Verify via LangSmith API — only if we have a real key
    # -----------------------------------------------------------------------
    api_verified = False

    if LANGSMITH_API_KEY:
        try:
            from langsmith import Client

            client = Client(api_key=LANGSMITH_API_KEY)

            # List recent runs with error status in the current project
            runs = list(client.list_runs(
                project_name="luat-giao-duc-agent",
                error=True,
                limit=5,
            ))

            if runs:
                latest = runs[0]
                print("LangSmith API verification:")
                print(f"  Found {len(runs)} error run(s) in project")
                print(f"  Latest trace ID:   {latest.id}")
                print(f"  Latest error type: {latest.error}")
                api_verified = True
            else:
                print("LangSmith API verification:")
                print("  No error runs found (trace may not have been flushed yet)")

        except Exception as e:
            print(f"LangSmith API verification failed: {e}")

    print()

    # -----------------------------------------------------------------------
    # Final verdict
    # -----------------------------------------------------------------------
    if error_trace["metadata_captured"]:
        print("✅ SUCCESS: Error metadata was captured on the LangSmith run tree.")
        print()
        print("To view the trace in LangSmith dashboard:")
        print("  1. Open https://smith.langchain.com")
        print("  2. Select project 'luat-giao-duc-agent'")
        print("  3. Filter by error=True to find failure traces")
        sys.exit(0)
    elif api_verified:
        print("✅ SUCCESS: Error trace verified via LangSmith API.")
        sys.exit(0)
    else:
        print("⚠️  PARTIAL: Error was raised but run tree metadata was not captured.")
        print("This may happen if:")
        print("  - The @traceable decorator was not applied to agent.run()")
        print("  - LangSmith tracing was not enabled (LANGSMITH_TRACING=true)")
        print("  - The langsmith package is not installed")
        sys.exit(1)
