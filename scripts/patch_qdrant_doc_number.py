import os
import sys
from qdrant_client import QdrantClient
from sqlalchemy import create_engine, text
from tqdm import tqdm
from dotenv import load_dotenv

# Ensure project root in sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

load_dotenv(os.path.join(project_root, ".env"))

from core.config import DB_URL

def patch_qdrant_doc_numbers():
    QDRANT_HOST = os.getenv("QDRANT_HOST", "http://localhost:6333")
    QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "legal_docs_openai")

    print("Connecting to PostgreSQL to retrieve document number mappings...")
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT id, doc_number FROM vbpl_db WHERE doc_number IS NOT NULL AND doc_number != ''")).fetchall()
        # Create map from doc_id (int) to doc_number (str)
        doc_id_to_number = {int(row[0]): str(row[1]) for row in result}
        print(f"✓ Retrieved {len(doc_id_to_number)} document mappings from PostgreSQL.")

    print(f"Connecting to Qdrant at {QDRANT_HOST}...")
    client = QdrantClient(url=QDRANT_HOST)

    # Scroll points and group them by doc_number
    print(f"Scrolling points from Qdrant collection '{QDRANT_COLLECTION}'...")
    
    scroll_limit = 500
    next_page_offset = None
    total_scrolled = 0
    
    # dict to group point IDs by their target doc_number
    # { doc_number: [point_id_1, point_id_2, ...] }
    grouped_updates = {}
    
    while True:
        points, next_page_offset = client.scroll(
            collection_name=QDRANT_COLLECTION,
            limit=scroll_limit,
            offset=next_page_offset,
            with_payload=True,
            with_vectors=False
        )
        
        if not points:
            break
            
        total_scrolled += len(points)
        
        for pt in points:
            payload = pt.payload or {}
            # Check if doc_number is already set
            if "doc_number" in payload:
                continue
                
            doc_id = payload.get("id")
            if doc_id is not None:
                try:
                    doc_id_int = int(doc_id)
                    doc_number = doc_id_to_number.get(doc_id_int)
                    if doc_number:
                        if doc_number not in grouped_updates:
                            grouped_updates[doc_number] = []
                        grouped_updates[doc_number].append(pt.id)
                except ValueError:
                    continue
                    
        if next_page_offset is None:
            break

    print(f"✓ Scrolled {total_scrolled} points in Qdrant.")
    
    if not grouped_updates:
        print("✅ Qdrant is already up-to-date! No points need patching.")
        return

    print(f"Updating {sum(len(ids) for ids in grouped_updates.values())} points in Qdrant with doc_numbers...")
    
    # Update points in batches grouped by doc_number for max performance
    for doc_number, point_ids in tqdm(grouped_updates.items(), desc="Updating Qdrant Payloads"):
        # Chunk point_ids if there are too many (highly unlikely for a single doc to have >500 chunks, but safe)
        chunk_size = 100
        for i in range(0, len(point_ids), chunk_size):
            batch_ids = point_ids[i:i+chunk_size]
            client.set_payload(
                collection_name=QDRANT_COLLECTION,
                payload={"doc_number": doc_number},
                points=batch_ids
            )
            
    print("✅ Qdrant Patch Complete!")

if __name__ == "__main__":
    patch_qdrant_doc_numbers()
