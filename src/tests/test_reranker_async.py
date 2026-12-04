"""Tests for async reranker methods."""
import asyncio
from unittest.mock import MagicMock, patch

import pytest


class TestVBPLRerankerAsync:
    """Test async methods on _VBPLReranker."""

    def _make_vbpl_reranker(self):
        """Create a _VBPLReranker with mocked CrossEncoder."""
        with patch("src.services.reranker.CrossEncoder") as mock_ce:
            mock_model = MagicMock()
            mock_model.predict.return_value = [0.5]
            mock_model.model.eval = MagicMock()
            mock_ce.return_value = mock_model

            with patch("torch.cuda.is_available", return_value=False):
                from src.services.reranker import _VBPLReranker
                return _VBPLReranker()

    def test_rerank_async_returns_same_results_as_sync(self):
        """Async rerank returns identical results to sync version."""
        fake_scores = [0.8, 0.3, 0.9, 0.5]

        with patch("src.services.reranker.CrossEncoder") as mock_ce:
            mock_model = MagicMock()
            mock_model.predict.return_value = fake_scores
            mock_model.model.eval = MagicMock()
            mock_ce.return_value = mock_model

            with patch("torch.cuda.is_available", return_value=False):
                from src.services.reranker import _VBPLReranker
                reranker = _VBPLReranker()

                documents = [
                    {"content": "doc1", "id": "1"},
                    {"content": "doc2", "id": "2"},
                    {"content": "doc3", "id": "3"},
                    {"content": "doc4", "id": "4"},
                ]

                sync_result = reranker.rerank("query", list(documents), top_n=4)

                documents2 = [
                    {"content": "doc1", "id": "1"},
                    {"content": "doc2", "id": "2"},
                    {"content": "doc3", "id": "3"},
                    {"content": "doc4", "id": "4"},
                ]
                async_result = asyncio.run(
                    reranker.rerank_async("query", documents2, top_n=4, batch_size=16)
                )

        assert len(sync_result) == len(async_result)
        for s, a in zip(sync_result, async_result):
            assert s["id"] == a["id"]
            assert abs(s["rerank_score"] - a["rerank_score"]) < 0.001

    def test_rerank_async_with_batch_size_16(self):
        """Async rerank uses batch_size=16 by default."""
        with patch("src.services.reranker.CrossEncoder") as mock_ce:
            mock_model = MagicMock()
            mock_model.predict.return_value = [0.5]
            mock_model.model.eval = MagicMock()
            mock_ce.return_value = mock_model

            with patch("torch.cuda.is_available", return_value=False):
                from src.services.reranker import _VBPLReranker
                reranker = _VBPLReranker()
                documents = [{"content": "doc1", "id": "1"}]

                asyncio.run(
                    reranker.rerank_async("query", documents, top_n=1)
                )

                call_kwargs = mock_model.predict.call_args[1]

        assert call_kwargs.get("batch_size") == 16

    def test_rerank_async_returns_empty_for_empty_docs(self):
        """Async rerank returns empty list for empty documents."""
        with patch("src.services.reranker.CrossEncoder") as mock_ce:
            mock_model = MagicMock()
            mock_model.model.eval = MagicMock()
            mock_ce.return_value = mock_model

            with patch("torch.cuda.is_available", return_value=False):
                from src.services.reranker import _VBPLReranker
                reranker = _VBPLReranker()
                result = asyncio.run(
                    reranker.rerank_async("query", [], top_n=5)
                )

        assert result == []

    def test_rerank_async_can_run_concurrently(self):
        """Async rerank can run concurrently with other async operations."""
        with patch("src.services.reranker.CrossEncoder") as mock_ce:
            mock_model = MagicMock()
            mock_model.predict.return_value = [0.7]
            mock_model.model.eval = MagicMock()
            mock_ce.return_value = mock_model

            with patch("torch.cuda.is_available", return_value=False):
                from src.services.reranker import _VBPLReranker
                reranker = _VBPLReranker()
                docs = [{"content": "test", "id": "1"}]

                async def concurrent_test():
                    r1, r2 = await asyncio.gather(
                        reranker.rerank_async("q1", list(docs), top_n=1),
                        reranker.rerank_async("q2", list(docs), top_n=1),
                    )
                    return r1, r2

                r1, r2 = asyncio.run(concurrent_test())

        assert len(r1) == 1
        assert len(r2) == 1
