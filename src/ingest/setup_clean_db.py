import os
import sys

# Ensure repo root is on sys.path so `import src...` works when executed as a script.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import subprocess
from sqlalchemy import create_engine, text

from src.core.config import DB_URL

# Fix encoding for Windows console
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

TABLE_NAME = "vbpl_db"

def run_pipeline():
    """
    Main pipeline to reset and fully prepare the legal database.
    1. Drop existing table
    2. Ingest Education documents from Hugging Face
    3. Filter only high-quality records (Field contains Education/Training)
    4. Standardize metadata into list format
    5. Finalize Schema (Drop legacy column)
    """
    if not DB_URL:
        print("CRITICAL: DATABASE_URL not found in .env")
        return

    print("=== STARTING LEGAL DATA PIPELINE ===")
    
    # Step 0: Clean Start
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        print(f"Cleaning up {TABLE_NAME}...")
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLE_NAME}"))
        conn.commit()

    # Step 1: Ingestion
    print("\n[Step 1/3] Ingesting from Hugging Face...")
    subprocess.run([sys.executable, "-m", "src.ingest.hf_full_ingest_v2"], check=True)

    # Step 2: Strict Standardization
    print("\n[Step 2/3] Standardizing Database (OR Filter)...")
    subprocess.run([sys.executable, "-m", "src.ingest.standardize_db"], check=True)

    # Step 3: Metadata Transformation
    print("\n[Step 3/4] Transforming Metadata to List format...")
    subprocess.run([sys.executable, "-m", "src.ingest.field_to_list"], check=True)

    # Step 4: Schema Finalization
    print("\n[Step 4/4] Finalizing Schema (Dropping legacy field column)...")
    with engine.connect() as conn:
        conn.execute(text(f"ALTER TABLE {TABLE_NAME} DROP COLUMN IF EXISTS field"))
        conn.commit()

    # Final Audit
    with engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) FROM {TABLE_NAME}")).scalar()
        ready = conn.execute(text(f"SELECT COUNT(*) FROM {TABLE_NAME} WHERE is_fetched = FALSE")).scalar()
        print(f"\n=== PIPELINE STEP 1 COMPLETE ===")
        print(f"Total Standardized Records: {total}")
        print(f"Records Ready for Chunking: {ready}")
        print(f"=========================")

    # Step 5: Chunk & push to Qdrant
    print("\n[Step 5/5] Chunking documents and pushing to Qdrant...")
    subprocess.run([sys.executable, "-m", "src.ingest.main_ingest"], check=True)

    # Step 6: Seed FAQ collection
    print("\n[Step 6/6] Seeding FAQ collection...")
    subprocess.run([sys.executable, "scripts/eval/seed_faq_collection.py"], check=True)

    print(f"\n=== SETUP COMPLETE ===")
    print(f"Database, Qdrant vector store, and FAQ collection are ready.")
    print(f"Run 'make neo4j-init && make neo4j-migrate' to populate the knowledge graph.")
    print(f"=========================")

if __name__ == "__main__":
    run_pipeline()
