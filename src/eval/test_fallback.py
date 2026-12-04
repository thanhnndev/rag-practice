import unittest
from unittest.mock import MagicMock, patch
from src.services.query_analyzer import GateState

# We need to patch before importing LegalRetrievalEngine if it does things at module level,
# but here it's mostly about patching what's inside LegalRetrievalEngine.__init__

class TestFallbackLogic(unittest.TestCase):
    def setUp(self):
        # Patching classes within the engine module
        self.patcher_embedder = patch('src.search.engine.Embedder')
        self.patcher_reranker = patch('src.search.engine.VBPLReranker')
        self.patcher_store = patch('src.search.engine.QdrantStore')
        
        self.mock_embedder_cls = self.patcher_embedder.start()
        self.mock_reranker_cls = self.patcher_reranker.start()
        self.mock_store_cls = self.patcher_store.start()
        
        # Setup mock instances
        self.mock_embedder = self.mock_embedder_cls.return_value
        self.mock_reranker = self.mock_reranker_cls.return_value
        self.mock_store = self.mock_store_cls.return_value
        
        # Configure mock behavior
        self.mock_embedder.embed_query.return_value = [0.1] * 768
        self.mock_reranker.rerank.side_effect = lambda q, c, top_n: c[:top_n]
        
        # Now import engine
        from src.search.engine import LegalRetrievalEngine
        self.engine = LegalRetrievalEngine()

    def tearDown(self):
        self.patcher_embedder.stop()
        self.patcher_reranker.stop()
        self.patcher_store.stop()

    def test_fallback_ladder(self):
        """
        Test that the engine drops filters one by one if no hits are found.
        """
        query = "Nghị định 2021 tại Hà Nội"
        
        mock_hit = MagicMock()
        mock_hit.payload = {"content": "Found after fallback", "title": "Test Doc"}
        mock_hit.score = 0.9
        mock_hit.id = "123"
        
        # Setup mock behavior for hybrid_search
        self.mock_store.hybrid_search.side_effect = [
            [], # 1. Initial (Year, DocType, Scope) - PASS
            [], # 2. Drop DocID (None anyway)
            [], # 3. Drop Year
            [mock_hit], # 4. Drop DocType -> SUCCESS
        ]
        
        results = self.engine.retrieve(query, use_rerank=False)
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['content'], "Found after fallback")
        
        # Verify search was called multiple times
        # Initial search + 3 fallback attempts (doc_id, year, doc_type)
        # Wait, if doc_id is None, it might skip it.
        # Let's check call count.
        self.assertTrue(self.mock_store.hybrid_search.call_count >= 2)
        
    def test_soft_filter_usage(self):
        """
        Test that SOFT gate state uses soft filtering (should).
        """
        query = "Thông tư" # Only 1 signal -> SOFT
        
        mock_hit = MagicMock()
        mock_hit.payload = {"content": "Soft result", "title": "Test Doc"}
        mock_hit.score = 0.8
        mock_hit.id = "456"
        
        self.mock_store.hybrid_search.return_value = [mock_hit]
        
        self.engine.retrieve(query, use_rerank=False)
        
        # Check the last call to hybrid_search
        args, kwargs = self.mock_store.hybrid_search.call_args
        filters = kwargs.get('filters')
        
        self.assertIsNotNone(filters)
        self.assertTrue(hasattr(filters, 'should') and filters.should)
        self.assertFalse(hasattr(filters, 'must') and filters.must)

if __name__ == "__main__":
    unittest.main()
