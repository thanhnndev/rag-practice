import unittest
from src.services.semantic_router import SemanticRouter, Intent

class TestSemanticRouter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.router = SemanticRouter()

    def test_chitchat(self):
        queries = ["Xin chào trợ lý", "Chào bạn", "Bạn tên là gì?"]
        for q in queries:
            intent, score, _ = self.router.route(q)
            print(f"Query: {q} -> Intent: {intent}, Score: {score:.4f}")
            self.assertEqual(intent, Intent.CHITCHAT)

    def test_ambiguous(self):
        queries = ["Văn bản này có hiệu lực bao lâu?", "Quyết định này do ai ký?"]
        for q in queries:
            intent, score, _ = self.router.route(q)
            print(f"Query: {q} -> Intent: {intent}, Score: {score:.4f}")
            self.assertEqual(intent, Intent.AMBIGUOUS)

    def test_out_of_scope(self):
        queries = ["Cách nấu phở bò", "Giá vàng hôm nay bao nhiêu?"]
        for q in queries:
            intent, score, _ = self.router.route(q)
            print(f"Query: {q} -> Intent: {intent}, Score: {score:.4f}")
            self.assertEqual(intent, Intent.OUT_OF_SCOPE)

    def test_legal(self):
        queries = ["Quy định về dạy thêm học thêm tại Cà Mau", "Học phí mầm non năm 2024"]
        for q in queries:
            intent, score, _ = self.router.route(q)
            print(f"Query: {q} -> Intent: {intent}, Score: {score:.4f}")
            self.assertEqual(intent, Intent.LEGAL_EDU)

if __name__ == "__main__":
    unittest.main()
