import os
import sys
import time
import hashlib
import uuid
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from tqdm import tqdm

# Ensure we can import from src
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

# Fix encoding for Windows safely
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

from src.core.config import DB_URL
from src.services.embedder import Embedder
from src.services.vector_store import QdrantStore
from src.ingest.md_chunker import MarkdownLegalChunker

load_dotenv()

class IngestionPipeline:
    def __init__(self):
        self.chunker = MarkdownLegalChunker()
        self.engine = create_engine(DB_URL)
        self.embedder = Embedder()  # Chọn giữa Google và Hugging Face dựa trên .env
        self.store = QdrantStore()
        # Đảm bảo collection được tạo sẵn với size đúng (ví dụ: 1536 cho OpenAI)
        vector_size = getattr(self.embedder, "vector_size", 1536)
        self.store.ensure_collection(vector_size=vector_size)

    def run(self, symptoms_limit=5, conn=None):
        target_msg = "ALL" if symptoms_limit is None else symptoms_limit
        print(f"🚀 STARTING BATCH INGESTION (Target: {target_msg} docs)...")
        
        if conn:
            self._do_run(conn, symptoms_limit)
        else:
            with self.engine.connect() as conn:
                self._do_run(conn, symptoms_limit)

    def _do_run(self, conn, symptoms_limit):
        query_str = """
            SELECT id, title, link, doc_type, doc_number, issue_date, effective_date, scope, status, content_md, field_list 
            FROM vbpl_db 
            WHERE is_fetched IS FALSE 
            ORDER BY id ASC 
        """
        
        if symptoms_limit is not None:
            query_str += " LIMIT :limit"
            query = text(query_str)
            docs = list(conn.execute(query, {"limit": symptoms_limit}).fetchall())
        else:
            query = text(query_str)
            docs = list(conn.execute(query).fetchall())
        
        if not docs:
            print("✅ All pending documents processed.")
            return

        all_chunks = []
        doc_ids_to_update = []

        # 1. Collect all chunks from all documents
        for doc in tqdm(docs, desc="Chunking Documents", unit="doc"):
            doc_id, title, link, doc_type, doc_number, issue_date, effective_date, scope, status, content_md, field_list = doc
            print(f"🔄 Đang xử lý tài liệu: {title} ({doc_number})")
            
            chunks = self.chunker.chunk_document({
                "id": doc_id, 
                "title": title, 
                "link": link, 
                "doc_type": doc_type,
                "doc_number": doc_number,
                "issue_date": issue_date,
                "effective_date": effective_date,
                "scope": scope,
                "status": status,
                "field_list": field_list
            }, content_md)
            
            # Only keep chunks with a reasonable semantic weight
            valid_chunks = [c for c in chunks if len(c["content"].strip()) >= 150]
            print(f"   -> Tạo được {len(valid_chunks)} chunks hợp lệ từ {len(chunks)} chunks gốc.")
            all_chunks.extend(valid_chunks)
            doc_ids_to_update.append(doc_id)

        if not all_chunks:
            print("⚠️ No valid chunks generated.")
            return

        print(f"⚡ Embedding {len(all_chunks)} chunks in batch...")
        
        # 2. Batch Embedding
        texts_to_embed = [c["content"] for c in all_chunks]
        
        # Increase batch size for GPU (local models) and remove sleep
        # Increase batch size for GPU (local models) and remove sleep
        model_type = os.getenv("EMBEDDING_MODEL", "OPENAI")
        is_local_model = model_type in ("HF", "LOCAL")
        batch_size = 256 if is_local_model else 100
        
        embeddings = []
        for i in tqdm(range(0, len(texts_to_embed), batch_size), desc="Embedding Batches", unit="batch"):
            print(f"   -> Đang embed batch từ {i} đến {min(i+batch_size, len(texts_to_embed))}...")
            sub_batch = texts_to_embed[i:i+batch_size]
            embeddings.extend(self.embedder.embed_batch(sub_batch))
            
            # Only sleep if using external Google API to avoid rate limits
            if not is_local_model:
                time.sleep(0.5)

        # 3. Create Points
        print(f"📡 Preparing {len(embeddings)} points for Qdrant...")
        from qdrant_client.http import models
        points = []
        for i, chunk in enumerate(tqdm(all_chunks, desc="Preparing Points", unit="pt")):
            vector = embeddings[i]
            text_content = chunk["content"]
            
            # Deterministic ID
            m = hashlib.md5()
            m.update(text_content.encode('utf-8'))
            deterministic_id = str(uuid.UUID(m.hexdigest()))
            
            points.append(models.PointStruct(
                id=deterministic_id,
                vector=vector,
                payload={"content": text_content, **chunk["metadata"]}
            ))
        
        # 4. Upsert in smaller batches to avoid "Payload too large" error
        if points:
            print(f"📡 Upserting {len(points)} points to Qdrant in batches...")
            qdrant_batch_size = 100  # Safe size for Qdrant payload limits
            for i in tqdm(range(0, len(points), qdrant_batch_size), desc="Upserting Batches", unit="batch"):
                print(f"   -> Upsert batch từ {i} đến {min(i + qdrant_batch_size, len(points))} vào Qdrant...")
                batch = points[i:i + qdrant_batch_size]
                self.store.upsert_points(batch)
            
            for d_id in doc_ids_to_update:
                conn.execute(text("UPDATE vbpl_db SET is_fetched = TRUE WHERE id = :id"), {"id": d_id})
            conn.commit()
            print(f"✅ SUCCESSFULLY INGESTED {len(doc_ids_to_update)} docs ({len(points)} vectors).")

if __name__ == "__main__":
    import sys
    # Lấy limit từ command line (nếu có), hoặc lấy giá trị mặc định bề mặt. 
    # Truyền 'default' hoặc 'all' để nạp toàn bộ. Dùng số nguyên nếu muốn giới hạn.
    raw_limit = sys.argv[1].lower() if len(sys.argv) > 1 else "default"
    
    if str(raw_limit) in ("default", "all"):
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            limit = 10  # Fallback nếu truyền chữ linh tinh
            
    pipeline = IngestionPipeline()
    pipeline.run(symptoms_limit=limit)
