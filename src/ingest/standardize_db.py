import os
import sys

# Ensure we can import from src when running as a script
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.core.config import DB_URL
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# Fix encoding
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv()


def standardize_db():
    if not DB_URL:
        print("DATABASE_URL not found.")
        return

    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        # Before deleting, check the count
        query_check = text("SELECT COUNT(*) FROM vbpl_db WHERE field ILIKE '%Giáo dục%' OR field ILIKE '%Đào tạo%'")
        keep_count = conn.execute(query_check).scalar()
        
        total_query = text("SELECT COUNT(*) FROM vbpl_db")
        total_count = conn.execute(total_query).scalar()
        
        print(f"Standardizing DB (Flexible: Education OR Training)...")
        print(f"Total records current: {total_count}")
        print(f"Records to KEEP (Field contains Giáo dục/Đào tạo): {keep_count}")
        
        # Deleting others (Strictly: must contain at least one keyword, otherwise delete)
        delete_query = text("""
            DELETE FROM vbpl_db 
            WHERE field IS NULL 
               OR field = ''
               OR field = '[]'
               OR (field NOT ILIKE '%Giáo dục%' AND field NOT ILIKE '%Đào tạo%')
        """)
        res = conn.execute(delete_query)
        conn.commit()
        
        print(f"DONE! Deleted {res.rowcount} records. Remaining: {keep_count}")

if __name__ == "__main__":
    standardize_db()
