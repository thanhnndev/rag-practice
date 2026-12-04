"""Tests for startup model preload lifecycle."""
import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src import main


class DummyApp:
    def __init__(self):
        self.state = SimpleNamespace()


def test_preload_models_skips_when_disabled():
    app = DummyApp()

    with patch.object(main, "PRELOAD_MODELS", False):
        asyncio.run(main._try_preload_models(app))

    assert app.state.model_ready is False
    assert app.state.model_error is None
    assert app.state.model_detail == "Model preload disabled"


def test_preload_models_marks_ready_on_success():
    app = DummyApp()
    embedder = SimpleNamespace(model_name="test-model", device="cpu")

    with patch.object(main, "PRELOAD_MODELS", True), \
         patch.object(main, "MODEL_PRELOAD_REQUIRED", True), \
         patch.object(main, "preload_embedder", return_value=embedder):
        asyncio.run(main._try_preload_models(app))

    assert app.state.model_ready is True
    assert app.state.model_error is None
    assert app.state.model_detail == "test-model on cpu"
    assert app.state.model_loaded_at is not None


def test_preload_models_raises_when_required_fails():
    app = DummyApp()

    with patch.object(main, "PRELOAD_MODELS", True), \
         patch.object(main, "MODEL_PRELOAD_REQUIRED", True), \
         patch.object(main, "preload_embedder", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError, match="boom"):
            asyncio.run(main._try_preload_models(app))

    assert app.state.model_ready is False
    assert app.state.model_error == "boom"
