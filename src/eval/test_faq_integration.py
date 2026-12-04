import unittest
from src.search.engine import LegalRetrievalEngine
from src.services.semantic_router import Intent

class TestFAQRetrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = LegalRetrievalEngine()

    def test_chitchat_faq(self):
        # Case 1: Chitchat match in FAQ
        query = "Xin chào"
        response = self.engine.retrieve(query)
        
        self.assertEqual(response['intent'], Intent.CHITCHAT)
        self.assertTrue(response['is_shortcut'])
        self.assertIn("trợ lý", response['answer'])
        print(f"\nChitchat Answer: {response['answer']}")

    def test_legal_fallback(self):
        # Case 2: Legal query should still work
        query = "Quy định về dạy thêm tại Hậu Giang"
        response = self.engine.retrieve(query, limit=1)
        
        self.assertEqual(response['intent'], Intent.LEGAL)
        self.assertFalse(response['is_shortcut'])
        self.assertTrue(len(response['candidates']) > 0)
        print(f"Legal Doc Found: {response['candidates'][0]['metadata']['title']}")

if __name__ == "__main__":
    unittest.main()
