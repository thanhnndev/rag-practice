import unittest
from src.services.semantic_router import SemanticRouter, Intent

class TestSemanticRouter(unittest.TestCase):
    def setUp(self):
        self.router = SemanticRouter()

    def test_routing(self):
        # Case 1: Chitchat
        intent, _, _ = self.router.route("xin chào trợ lý")
        self.assertEqual(intent, Intent.CHITCHAT)

        # Case 2: OOS
        intent, _, _ = self.router.route("kết quả bóng đá hôm nay")
        self.assertEqual(intent, Intent.OUT_OF_SCOPE)

        # Case 3: Ambiguous (No context)
        intent, _, _ = self.router.route("văn bản này quy định gì?")
        self.assertEqual(intent, Intent.AMBIGUOUS)

        # Case 4: Ambiguous (With context) -> Should be LEGAL
        intent, _, _ = self.router.route("văn bản này quy định gì?", has_context=True)
        self.assertEqual(intent, Intent.LEGAL_EDU)

        # Case 5: Legal (Specific)
        intent, _, _ = self.router.route("điều kiện thăng hạng giáo viên hạng 2")
        self.assertEqual(intent, Intent.LEGAL_EDU)

        # Case 6: Not Ambiguous if Doc ID is present
        intent, _, _ = self.router.route("văn bản này số 12/2024/TT-BGDĐT quy định gì?")
        self.assertEqual(intent, Intent.LEGAL_EDU)

if __name__ == "__main__":
    unittest.main()
