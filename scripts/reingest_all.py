import os
import sys
import subprocess
from sqlalchemy import create_engine, text

# Add project root to sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

from src.core.config import DB_URL

def main():
    print("=== RE-INGESTION PIPELINE ===")
    
    # Force GPU usage for SentenceTransformers embeddings under the old VRAM memory constraint
    os.environ["HF_DEVICE"] = "cuda"
    print("🚀 GPU Mode enabled: HF_DEVICE = cuda (VRAM checks still apply)")
    
    # Step 1: Reset is_fetched in Postgres
    print("\n[Step 1/3] Resetting 'is_fetched = FALSE' in Postgres...")
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        conn.execute(text("UPDATE vbpl_db SET is_fetched = FALSE"))
        conn.commit()
    print("✅ Postgres table 'vbpl_db' has been reset successfully.")

    # Step 2: Clear and recreate Qdrant collection
    print("\n[Step 2/3] Re-initializing Qdrant collection...")
    subprocess.run([sys.executable, "-m", "src.ingest.init_qdrant"], check=True)

    # Step 3: Run main ingestion to re-chunk, re-embed, and upsert
    print("\n[Step 3/3] Running main ingestion pipeline (all)...")
    subprocess.run([sys.executable, "-m", "src.ingest.main_ingest", "all"], check=True)

    print("\n🎉 RE-INGESTION PIPELINE COMPLETED SUCCESSFULLY!")

if __name__ == "__main__":
    main()
