import os
import sys
import json
import re
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.core.config import DB_URL
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import ARRAY, TEXT
from dotenv import load_dotenv

# Fix encoding
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv()


def transform_fields_to_list():
    if not DB_URL:
        print("DATABASE_URL not found.")
        return

    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        print("Adding column 'field_list' (TEXT[])...")
        try:
            conn.execute(text("ALTER TABLE vbpl_db ADD COLUMN field_list TEXT[]"))
            conn.commit()
        except Exception as e:
            conn.rollback()
            # Likely already exists, we continue

        print("Transforming fields (Aggressive cleaning & Transactional Update)...")
        res = conn.execute(text("SELECT id, field FROM vbpl_db")).fetchall()
        
        success_count = 0
        try:
            for row_id, field_raw in res:
                if not field_raw: continue
                
                # Step 1: Detect/Parse JSON or Standard String
                parts = []
                raw_stripped = field_raw.strip()
                if raw_stripped.startswith('[') and raw_stripped.endswith(']'):
                    try:
                        parts = json.loads(raw_stripped)
                        if isinstance(parts, str): parts = json.loads(parts)
                    except:
                        parts = [p.strip() for p in re.split(r'[\n,]', raw_stripped) if p.strip()]
                else:
                    parts = [p.strip() for p in field_raw.split("\n") if p.strip()]
                
                # Step 2: Sanitize
                clean_parts = []
                for p in parts:
                    if isinstance(p, list):
                        for sub in p:
                            s_clean = str(sub).strip('[]"\' \n\t')
                            # Remove numeric prefix like "0: ", "1. "
                            s_clean = re.sub(r'^\d+[\s\.:-]\s*', '', s_clean)
                            if s_clean: clean_parts.append(s_clean)
                    else:
                        p_clean = str(p).strip('[]"\' \n\t')
                        # Remove numeric prefix like "0: ", "1. "
                        p_clean = re.sub(r'^\d+[\s\.:-]\s*', '', p_clean)
                        if p_clean: clean_parts.append(p_clean)
                
                final_parts = list(dict.fromkeys(clean_parts))
                
                # Update
                conn.execute(
                    text("UPDATE vbpl_db SET field_list = :parts WHERE id = :id"),
                    {"parts": final_parts, "id": row_id}
                )
                success_count += 1
                if success_count % 100 == 0:
                    print(f"Prepared {success_count} updates...")

            # Commit the entire batch
            conn.commit()
            print(f"DONE! Successfully committed {success_count} updates.")
        except Exception as e:
            conn.rollback()
            print(f"CRITICAL ERROR: Transaction rolled back. Reason: {e}")

if __name__ == "__main__":
    transform_fields_to_list()
