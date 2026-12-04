import os
import sys
from qdrant_client import QdrantClient
from qdrant_client.http import models
from dotenv import load_dotenv

load_dotenv()

# Add project root to path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:27453")
from src.core.config import QDRANT_COLLECTION as DEFAULT_QDRANT_COLLECTION
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", DEFAULT_QDRANT_COLLECTION)

def _infer_vector_size() -> int:
    env_dim = os.getenv("QDRANT_VECTOR_SIZE")
    if env_dim:
        return int(env_dim)
    
    # Default based on typical legal embedders
    embedding_model = os.getenv("EMBEDDING_MODEL", "HF").upper()
    if embedding_model == "GOOGLE":
        return 768
    return 384 # Default for MiniLM

VECTOR_SIZE = _infer_vector_size()

def init_qdrant(force_recreate=True):
    print(f"🔄 Connecting to Qdrant at: {QDRANT_URL}")
    client = QdrantClient(url=QDRANT_URL)

    collections = client.get_collections().collections
    exists = any(c.name == COLLECTION_NAME for c in collections)

    if exists:
        if force_recreate:
            print(f"🗑️ Deleting existing collection '{COLLECTION_NAME}'...")
            client.delete_collection(COLLECTION_NAME)
        else:
            print(f"⚠️ Collection '{COLLECTION_NAME}' already exists. Skipping.")
            return

    print(f"✨ Creating collection '{COLLECTION_NAME}' (dim={VECTOR_SIZE})...")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=VECTOR_SIZE, 
            distance=models.Distance.COSINE
        ),
    )

    # --- PAYLOAD INDEXING (Critical for RAG filtering) ---
    index_fields = [
        ("id", models.PayloadSchemaType.KEYWORD),       # Document UUID/Integer ID
        ("doc_type", models.PayloadSchemaType.KEYWORD), # Luật, Nghị định...
        ("year", models.PayloadSchemaType.KEYWORD),     # Năm ban hành
        ("scope", models.PayloadSchemaType.KEYWORD),    # Địa phương/Trung ương
        ("status", models.PayloadSchemaType.KEYWORD),   # Hiệu lực
        ("link", models.PayloadSchemaType.KEYWORD),     # Nguồn URL
    ]

    for field_name, schema_type in index_fields:
        print(f"📑 Creating keyword index for: {field_name}")
        client.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name=field_name,
            field_schema=schema_type,
        )
    
    # --- FULL TEXT INDEX (For BM25 Hybrid Search) ---
    print(f"🔍 Creating Full-text index for 'content'...")
    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="content",
        field_schema=models.TextIndexParams(
            type="text",
            tokenizer=models.TokenizerType.MULTILINGUAL,
            min_token_len=2,
            max_token_len=25,
            lowercase=True,
        ),
    )
    
    print(f"✅ Success! Collection '{COLLECTION_NAME}' is ready for ingestion.")

if __name__ == "__main__":
    # If run directly, default to force recreate for a clean slate
    init_qdrant(force_recreate=True)
