import unittest
from src.search.engine import LegalRetrievalEngine
from src.services.semantic_router import Intent

class TestContextAwareRetrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = LegalRetrievalEngine()

    def test_context_flow(self):
        # Bước 1: Truy vấn chính để lấy Doc ID
        query1 = "Ban hành quy định về dạy thêm, học thêm trên địa bàn tỉnh Hậu Giang"
        response1 = self.engine.retrieve(query1, limit=1)
        
        self.assertEqual(response1['intent'], Intent.LEGAL)
        results1 = response1['candidates']
        self.assertTrue(len(results1) > 0)
        
        last_doc_link = results1[0]['metadata']['link']
        print(f"\nStep 1: Found Doc Link: {last_doc_link}")
        
        # Bước 2: Truy vấn mơ hồ kèm theo Context
        # Với has_context=True (vì last_doc_id có giá trị), router sẽ không trả về AMBIGUOUS
        query2 = "Quyết định này có hiệu lực sau bao lâu kể từ ngày ký?"
        response2 = self.engine.retrieve(query2, limit=5, last_doc_id=last_doc_link)
        
        self.assertEqual(response2['intent'], Intent.LEGAL)
        results2 = response2['candidates']
        print(f"Step 2 (With Context): Found {len(results2)} results")
        
        # Kiểm tra xem kết quả có thuộc về văn bản đó không
        found_correct = False
        for res in results2:
            self.assertEqual(res['metadata']['link'], last_doc_link)
            if "10 ngày" in res['content']:
                print(f"SUCCESS: Found the answer '10 ngày' in the context of Document: {last_doc_link}")
                found_correct = True
                break
        
        if not found_correct:
            self.fail("Could not find the answer '10 ngày' even with context.")

if __name__ == "__main__":
    unittest.main()
