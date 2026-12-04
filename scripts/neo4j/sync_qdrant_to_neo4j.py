
import os
import asyncio
from qdrant_client import QdrantClient
from neo4j import GraphDatabase
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

# Config
QDRANT_HOST = os.getenv("QDRANT_HOST", "http://qdrant:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
NEO4J_USER = os.getenv("NEO4J_USERNAME", os.getenv("NEO4J_USER", "neo4j"))
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "legal_docs")

qdrant_kwargs = {"url": QDRANT_HOST}
if QDRANT_API_KEY:
    qdrant_kwargs["api_key"] = QDRANT_API_KEY

async def sync_ids():
    print(f"🔄 Syncing IDs from Qdrant ({COLLECTION_NAME}) to Neo4j...")
    
    q_client = QdrantClient(**qdrant_kwargs)
    n_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    # Fetch points from Qdrant
    # Note: We use scroll to get all points
    limit = 100
    next_page = None
    total_synced = 0
    
    while True:
        points, next_page = q_client.scroll(
            collection_name=COLLECTION_NAME,
            limit=limit,
            offset=next_page,
            with_payload=True,
            with_vectors=False
        )
        
        if not points:
            break
            
        # Batch update Neo4j
        batch_data = []
        for p in points:
            # The 'id' in payload is the Document ID
            # Ensure it's an integer for Neo4j MATCH if possible
            raw_doc_id = p.payload.get("id")
            try:
                doc_id = int(raw_doc_id) if raw_doc_id is not None else None
            except (ValueError, TypeError):
                doc_id = raw_doc_id

            batch_data.append({
                "chunk_id": str(p.id),
                "content": p.payload.get("content", ""),
                "doc_id": doc_id
            })
            
        with n_driver.session() as session:
            session.run("""
                UNWIND $batch AS item
                MERGE (c:Chunk {id: item.chunk_id})
                SET c.content = item.content
                WITH c, item
                MATCH (d:Document {id: item.doc_id})
                MERGE (c)-[:PART_OF]->(d)
            """, batch=batch_data)
        
        total_synced += len(points)
        
        print(f"Synced {total_synced} chunks...")
        if next_page is None:
            break

    n_driver.close()
    print(f"✅ Finished syncing {total_synced} chunks to Neo4j.")

if __name__ == "__main__":
    asyncio.run(sync_ids())
