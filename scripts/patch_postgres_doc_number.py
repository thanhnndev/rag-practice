import os
import sys
import pandas as pd
from sqlalchemy import create_engine, text
from tqdm import tqdm

# Ensure project root is in system path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from core.config import DB_URL

# Robust url standardizer from hf_full_ingest_v2.py
def standardize_vbpl_url(url):
    if not url or pd.isna(url): return ''
    url = str(url).strip()
    import re
    match = re.search(r"ItemID=([\d\w-]+)", url)
    if match:
        item_id = match.group(1)
        return f"https://vbpl.vn/van-ban/chi-tiet/--{item_id}"
    return url

def clean_text(s):
    if not s or pd.isna(s): return ''
    s = str(s).strip()
    if not s: return ''
    return s[0].upper() + s[1:] if len(s) > 1 else s.upper()

def patch_doc_number():
    LOCAL_PATH = "data/vbpl_temp.parquet"
    if not os.path.exists(LOCAL_PATH):
        print(f"Error: Local parquet file not found at {LOCAL_PATH}.")
        return

    print("Connecting to PostgreSQL database...")
    engine = create_engine(DB_URL)
    
    # 1. Add doc_number column if not exists
    with engine.connect() as conn:
        print("Ensuring 'doc_number' column exists...")
        conn.execute(text("ALTER TABLE vbpl_db ADD COLUMN IF NOT EXISTS doc_number TEXT"))
        conn.commit()

    # 2. Load parquet mapping
    print("Loading mapping from local parquet file...")
    df = pd.read_parquet(LOCAL_PATH, columns=['url', 'Số ký hiệu'])
    df['standardized_link'] = df['url'].apply(standardize_vbpl_url)
    df['doc_number_cleaned'] = df['Số ký hiệu'].apply(clean_text)
    
    # Build dictionary for fast lookups
    mapping = dict(zip(df['standardized_link'], df['doc_number_cleaned']))
    print(f"Loaded {len(mapping)} mappings from parquet.")

    # 3. Retrieve database records
    with engine.connect() as conn:
        records = conn.execute(text("SELECT id, link, doc_number FROM vbpl_db")).fetchall()
        print(f"Retrieved {len(records)} records from PostgreSQL.")

        # Batch update database
        update_list = []
        for r_id, link, existing_doc_number in records:
            if existing_doc_number:  # already has a doc_number, skip
                continue
            
            mapped_number = mapping.get(link)
            if mapped_number:
                update_list.append({"id": r_id, "doc_number": mapped_number})

        if not update_list:
            print("No records need patching (all have doc_number or no match found).")
            return

        print(f"Patching {len(update_list)} records in PostgreSQL...")
        
        # Perform updates in transactions
        batch_size = 500
        for i in tqdm(range(0, len(update_list), batch_size), desc="Updating PostgreSQL", unit="batch"):
            batch = update_list[i:i+batch_size]
            conn.execute(
                text("UPDATE vbpl_db SET doc_number = :doc_number WHERE id = :id"),
                batch
            )
        conn.commit()
        print("✅ PostgreSQL Patch Complete!")

if __name__ == "__main__":
    patch_doc_number()
