#!/usr/bin/env python3
"""
Performance Analysis Script for Current Legal RAG System
"""
import time
import asyncio
from sqlalchemy import create_engine, text
from qdrant_client import QdrantClient
from core.config import DB_URL
from services.embedder import Embedder
from services.vector_store import QdrantStore
from search.engine import LegalRetrievalEngine

def analyze_database():
    """Analyze the current database state"""
    print("🔍 Analyzing Database State...")
    
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        # Count total documents
        total_docs = conn.execute(text("SELECT COUNT(*) FROM vbpl_db")).scalar()
        print(f"  Total legal documents: {total_docs}")
        
        # Count processed documents
        processed_docs = conn.execute(text("SELECT COUNT(*) FROM vbpl_db WHERE is_fetched = TRUE")).scalar()
        print(f"  Processed documents: {processed_docs}")
        
        # Count unprocessed documents
        unprocessed_docs = conn.execute(text("SELECT COUNT(*) FROM vbpl_db WHERE is_fetched = FALSE")).scalar()
        print(f"  Unprocessed documents: {unprocessed_docs}")

def analyze_vector_store():
    """Analyze the current vector store state"""
    print("\n🔍 Analyzing Vector Store State...")
    
    store = QdrantStore()
    try:
        collection_info = store.client.get_collection(store.collection_name)
        print(f"  Collection: {store.collection_name}")
        print(f"  Total vectors: {collection_info.points_count}")
        print(f"  Vector size: {collection_info.config.params.vectors.size}")
        print(f"  Distance: {collection_info.config.params.vectors.distance}")
    except Exception as e:
        print(f"  ❌ Error accessing collection: {e}")

def analyze_embedding_performance():
    """Analyze embedding performance"""
    print("\n🔍 Analyzing Embedding Performance...")
    
    embedder = Embedder()
    
    # Test single embedding
    test_text = "Đây là văn bản pháp luật mẫu để kiểm tra hiệu năng nhúng."
    start_time = time.time()
    embedding = embedder.embed_text(test_text)
    single_time = time.time() - start_time
    print(f"  Single embedding time: {single_time:.3f}s")
    print(f"  Vector dimension: {len(embedding)}")
    
    # Test batch embedding
    test_texts = [f"Đây là văn bản pháp luật mẫu #{i} để kiểm tra hiệu năng nhúng." for i in range(10)]
    start_time = time.time()
    batch_embeddings = embedder.embed_batch(test_texts)
    batch_time = time.time() - start_time
    print(f"  Batch (10) embedding time: {batch_time:.3f}s")
    print(f"  Average per item: {batch_time/10:.3f}s")
    print(f"  Speedup factor: {single_time/(batch_time/10):.2f}x")

def analyze_search_performance():
    """Analyze search performance"""
    print("\n🔍 Analyzing Search Performance...")
    
    engine = LegalRetrievalEngine()
    
    test_queries = [
        "học phí đại học",
        "quy định về bằng cấp",
        "chế độ giáo viên",
        "tiêu chuẩn cơ sở giáo dục"
    ]
    
    for query in test_queries:
        print(f"  Testing query: '{query}'")
        
        # Sync search
        start_time = time.time()
        results_sync = engine.retrieve(query, limit=5)
        sync_time = time.time() - start_time
        print(f"    Sync search time: {sync_time:.3f}s, Results: {len(results_sync.get('candidates', []))}")
        
        # Async search
        start_time = time.time()
        results_async = asyncio.run(engine.retrieve_async(query, limit=5))
        async_time = time.time() - start_time
        print(f"    Async search time: {async_time:.3f}s, Results: {len(results_async.get('candidates', []))}")

def main():
    print("🚀 Starting Performance Analysis of Legal RAG System\n")
    
    analyze_database()
    analyze_vector_store()
    analyze_embedding_performance()
    analyze_search_performance()
    
    print("\n✅ Performance Analysis Complete")

if __name__ == "__main__":
    main()