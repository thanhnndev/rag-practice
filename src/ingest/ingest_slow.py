import time
import sys
import os

# Ensure repo root is on sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.ingest.main_ingest import IngestionPipeline

def run_slow_ingestion(total_to_ingest=660, sleep_time=5):
    print(f"🚀 STARTING SLOW INGESTION ({total_to_ingest} docs, {sleep_time}s delay)...")
    pipeline = IngestionPipeline()
    
    try:
        with pipeline.engine.connect() as conn:
            for i in range(total_to_ingest):
                print(f"\n[Doc {i+1}/{total_to_ingest}]")
                try:
                    # Ingest only 1 document per iteration using shared connection
                    pipeline.run(symptoms_limit=1, conn=conn)
                    print(f"😴 Sleeping for {sleep_time}s to avoid Rate Limit...")
                    time.sleep(sleep_time)
                except Exception as e:
                    print(f"❌ Error at doc {i+1}: {e}")
                    print("⏳ Waiting 10s before retrying...")
                    time.sleep(10)
                    continue
    finally:
        # Explicitly close the pool to prevent resource leaks
        pipeline.engine.dispose()
        print("🔌 Database engine pool disposed.")

if __name__ == "__main__":
    limit = 660
    if len(sys.argv) > 1:
        limit = int(sys.argv[1])
    run_slow_ingestion(total_to_ingest=limit)
