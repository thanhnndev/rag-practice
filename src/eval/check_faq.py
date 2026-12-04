import json
from qdrant_client import QdrantClient

def test_faq_retrieval():
    client = QdrantClient("localhost", port=27453)
    collection_name = "faq_kb_openai"
    
    # Giả lập 2 câu howto
    queries = [
        "Làm thế nào để xin miễn giảm học phí?",
        "Làm thế nào để xin nghỉ phép cho giáo viên?"
    ]
    
    # Vì tôi không có embedder trực tiếp ở đây, tôi sẽ kiểm tra xem collection có dữ liệu không
    try:
        count = client.count(collection_name=collection_name).count
        print(f"Collection {collection_name} has {count} points.")
        
        # Thử lấy ra 5 mẫu để xem nội dung
        samples = client.scroll(collection_name=collection_name, limit=5)[0]
        for s in samples:
            print(f"Q: {s.payload.get('question')} | A: {s.payload.get('answer')[:50]}...")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_faq_retrieval()
