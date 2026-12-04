import os
import sys
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# Path handling for running as a standalone script
if __name__ == "__main__":
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if project_root not in sys.path:
        sys.path.append(project_root)

from src.core.config import DB_URL
from src.ingest.md_chunker import MarkdownLegalChunker

load_dotenv()

def audit_chunks_integrity():
    """
    Audits the chunking process for a sample document to ensure metadata integrity 
    (specifically chunk_len consistency).
    """
    engine = create_engine(DB_URL)
    chunker = MarkdownLegalChunker()
    
    with engine.connect() as conn:
        # Get 1 sample document
        result = conn.execute(text("SELECT id, title, content_md FROM vbpl_db LIMIT 1"))
        doc = result.fetchone()
        
        if not doc:
            print("⚠️ No documents found in DB to audit.")
            return
        
        doc_id, title, content_md = doc
        print(f"=== 🔍 AUDITING CHUNK INTEGRITY: {title} (ID: {doc_id}) ===")
        
        # Run chunking
        metadata = {"id": doc_id, "title": title}
        chunks = chunker.chunk_document(metadata, content_md)
        
        print(f"Total chunks generated: {len(chunks)}")
        
        # Validation Logic: Check for length consistency
        errors = []
        for i, chunk in enumerate(chunks):
            reported_len = chunk['metadata'].get('chunk_len', 0)
            actual_len = len(chunk['content'])
            if reported_len != actual_len:
                errors.append(f"Chunk {i+1}: Reported {reported_len} vs Actual {actual_len}")
        
        if errors:
            print(f"❌ DISCREPANCY FOUND in {len(errors)} chunks!")
            for err in errors[:5]: print(err)
            return False
        else:
            print("✅ Metadata 'chunk_len' is consistent with actual content length.")

        # Preview Top 3
        print("\n--- 📄 SAMPLE CHUNKS PREVIEW (Top 3) ---")
        for i, chunk in enumerate(chunks[:3]):
            print(f"\n[CHUNK {i+1}]")
            print(f"BREADCRUMB: {chunk['metadata'].get('breadcrumb')}")
            print(f"REPORTED LEN: {chunk['metadata'].get('chunk_len')}")
            print("-" * 20)
            content_preview = chunk['content']
            print(content_preview[:400] + "..." if len(content_preview) > 400 else content_preview)
            print("=" * 40)
        
        return True

if __name__ == "__main__":
    audit_chunks_integrity()
