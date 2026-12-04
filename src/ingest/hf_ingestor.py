import os
import sys

# Ensure we can import from src when running as a script
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.core.config import DB_URL
import psycopg2
import psycopg2.extras
from datasets import load_dataset
from dotenv import load_dotenv
import re

# Load environment variables from .env file
load_dotenv()

# Database connection configuration
# We use DATABASE_URL from .env which is already formatted for SQLAlchemy/Psycopg2


if not DB_URL:
    print("CRITICAL: DATABASE_URL not found in environment.")
    sys.exit(1)

def setup_database():
    """Create the legal_documents table if it doesn't exist."""
    print("Setting up database structure...")
    try:
        # Connect using the DB_URL from environment
        conn = psycopg2.connect(DB_URL.replace("postgresql+psycopg2://", "postgresql://"))
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS legal_documents (
                id SERIAL PRIMARY KEY,
                doc_id TEXT UNIQUE,
                title TEXT,
                content TEXT,
                scope TEXT,
                industry TEXT,
                metadata JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        print("Database setup complete.")
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error setting up database: {e}")

def tag_document(title, content):
    """Detect school levels and other tags from document text."""
    tags = []
    text = (title + " " + content).lower()
    
    mapping = {
        r"mầm non|nhà trẻ|mẫu giáo": "level:preschool",
        r"tiểu học": "level:primary",
        r"trung học cơ sở|thcs": "level:secondary",
        r"trung học phổ thông|thpt": "level:highschool",
        r"đại học|cao đẳng": "level:higher_education",
        r"sau đại học|thạc sĩ|tiến sĩ": "level:postgraduate",
        r"giáo dục thường xuyên": "type:continuing_education",
        r"giáo dục nghề nghiệp": "type:vocational_education"
    }
    
    for pattern, tag in mapping.items():
        if re.search(pattern, text):
            tags.append(tag)
            
    return list(set(tags))

def ingest_hf_data():
    """Load, filter and ingest data from Hugging Face."""
    dataset_name = "doanhieung/vbpl"
    print(f"Loading dataset '{dataset_name}'...")
    
    try:
        # We load the whole dataset or stream it if it's too large
        # For filtering, loading in memory is fine if it fits, otherwise use streaming=True
        ds = load_dataset(dataset_name, split="train")
        
        conn = psycopg2.connect(DB_URL.replace("postgresql+psycopg2://", "postgresql://"))
        cur = conn.cursor()
        
        count = 0
        skipped = 0
        total = len(ds)
        
        print(f"Processing {total} documents...")
        
        for i, doc in enumerate(ds):
            # Filtering criteria
            # Based on vbpl.vn metadata structure:
            # scope (Phạm vi): 'Toàn quốc'
            # industry (Lĩnh vực/Ngành): 'Giáo dục và Đào tạo'
            
            # Dataset column names might vary, so we check common mappings
            scope = doc.get('scope', doc.get('pham_vi', ''))
            industry = doc.get('industry', doc.get('linh_vuc', ''))
            
            if scope == 'Toàn quốc' and industry == 'Giáo dục và Đào tạo':
                title = doc.get('title', 'No Title')
                content = doc.get('content', '')
                doc_id = doc.get('id', doc.get('doc_id', f"hf_{i}"))
                
                # Metadata enrichment
                tags = tag_document(title, content)
                
                doc_metadata = {
                    "source": "huggingface",
                    "dataset": dataset_name,
                    "tags": tags,
                    "original_metadata": {k: v for k, v in doc.items() if k not in ['content', 'title']}
                }
                
                # Upsert into PostgreSQL
                cur.execute("""
                    INSERT INTO legal_documents (doc_id, title, content, scope, industry, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (doc_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        content = EXCLUDED.content,
                        metadata = EXCLUDED.metadata,
                        scope = EXCLUDED.scope,
                        industry = EXCLUDED.industry;
                """, (
                    doc_id, 
                    title, 
                    content, 
                    scope, 
                    industry, 
                    psycopg2.extras.Json(doc_metadata)
                ))
                
                count += 1
                if count % 50 == 0:
                    print(f"Done {i+1}/{total} - Ingested: {count}")
                    conn.commit()
            else:
                skipped += 1
        
        conn.commit()
        print(f"Success! Total ingested: {count}, Skipped: {skipped}")
        
        cur.close()
        conn.close()
        
    except Exception as e:
        print(f"An error occurred during ingestion: {e}")
        if 'datasets' not in str(e):
             print("\nTIP: If you see 'ModuleNotFoundError: No module named datasets', please run: pip install datasets")

if __name__ == "__main__":
    setup_database()
    ingest_hf_data()
