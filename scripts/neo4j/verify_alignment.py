from qdrant_client import QdrantClient
from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

load_dotenv()

QDRANT_HOST = os.getenv("QDRANT_HOST", "http://qdrant:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "legal_docs")
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
NEO4J_USER = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

_qdrant_kwargs = {"url": QDRANT_HOST}
if QDRANT_API_KEY:
    _qdrant_kwargs["api_key"] = QDRANT_API_KEY

def verify_alignment():
    print("Connecting to systems...")
    qdrant_client = QdrantClient(**_qdrant_kwargs)
    neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    # 1. Fetch some Chunk nodes from Neo4j
    neo4j_query = """
    MATCH (c:Chunk {doc_number: "13/2022/NQ-HĐND"})
    RETURN c.id as id, substring(c.content, 0, 80) as snippet
    LIMIT 3
    """
    
    with neo4j_driver.session() as session:
        result = session.run(neo4j_query)
        neo4j_chunks = list(result)
        
    print(f"\nFetched {len(neo4j_chunks)} chunks from Neo4j:")
    for rc in neo4j_chunks:
        print(f" - Neo4j Chunk ID: {rc['id']} | Snippet: {rc['snippet'].replace('\n', ' ')}...")
        
    # 2. Check if these exact IDs exist in Qdrant and their contents match
    print("\nQuerying Qdrant for these exact IDs...")
    ids_to_fetch = [c['id'] for c in neo4j_chunks]
    
    try:
        qdrant_points = qdrant_client.retrieve(
            collection_name=QDRANT_COLLECTION,
            ids=ids_to_fetch,
            with_payload=True,
            with_vectors=False
        )
        
        print(f"\nFound {len(qdrant_points)} matching points in Qdrant!")
        for pt in qdrant_points:
            print(f" - Qdrant Point ID: {pt.id}")
            print(f"   Payload Doc Number: {pt.payload.get('doc_number')}")
            print(f"   Payload Title: {pt.payload.get('title')}")
            print(f"   Snippet Match: {pt.payload.get('content', '')[:80].replace('\n', ' ')}...")
            
    except Exception as e:
        print(f"Error querying Qdrant: {e}")
        
    neo4j_driver.close()

if __name__ == "__main__":
    verify_alignment()
