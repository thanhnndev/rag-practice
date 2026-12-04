"""Tests for async embedder methods."""
import asyncio
from unittest.mock import MagicMock, patch

import numpy as np
import pytest


class TestHuggingFaceEmbedderAsync:
    """Test async methods on HuggingFaceEmbedder."""

    def _make_hf_embedder(self, fake_embedding=None):
        """Create a HuggingFaceEmbedder with mocked SentenceTransformer."""
        if fake_embedding is None:
            fake_embedding = [0.1, 0.2, 0.3, 0.4, 0.5]

        with patch("sentence_transformers.SentenceTransformer") as mock_st:
            with patch("torch.cuda.is_available", return_value=False):
                with patch("huggingface_hub.login"):
                    mock_model = MagicMock()
                    mock_model.encode.return_value = np.array(fake_embedding)
                    mock_model.get_sentence_embedding_dimension.return_value = len(fake_embedding)
                    mock_st.return_value = mock_model

                    from src.services.embedder import HuggingFaceEmbedder
                    return HuggingFaceEmbedder()

    def test_embed_query_async_returns_same_as_sync(self):
        """Async embed_query returns identical result to sync version."""
        embedder = self._make_hf_embedder([0.1, 0.2, 0.3])

        sync_result = embedder.embed_query("test query")
        async_result = asyncio.run(embedder.embed_query_async("test query"))

        assert sync_result == async_result

    def test_embed_batch_async_returns_same_as_sync(self):
        """Async embed_batch returns identical result to sync version."""
        fake_embeddings = [
            [0.1, 0.2, 0.3],
            [0.4, 0.5, 0.6],
            [0.7, 0.8, 0.9],
        ]
        embedder = self._make_hf_embedder()
        embedder.model.encode.return_value = np.array(fake_embeddings)

        sync_result = embedder.embed_batch(["a", "b", "c"])
        async_result = asyncio.run(
            embedder.embed_batch_async(["a", "b", "c"])
        )

        assert sync_result == async_result

    def test_async_methods_work_with_asyncio_gather(self):
        """Async methods can run concurrently with asyncio.gather."""
        embedder = self._make_hf_embedder()
        embedder.model.encode.side_effect = lambda x: np.array([0.1, 0.2, 0.3])

        async def gather_test():
            results = await asyncio.gather(
                embedder.embed_query_async("query1"),
                embedder.embed_query_async("query2"),
                embedder.embed_query_async("query3"),
            )
            return results

        results = asyncio.run(gather_test())
        assert len(results) == 3
        assert results[0] == results[1] == results[2]
