import os
import sys

# Ensure we can import from src when running as a script
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.core.config import DB_URL
import pandas as pd
import requests
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from markdownify import markdownify as md

# Fix encoding
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv()

TABLE_NAME = "vbpl_db"
PARQUET_URL = "https://huggingface.co/datasets/doanhieung/vbpl/resolve/main/vbpl.parquet"
LOCAL_PATH = "data/vbpl_temp.parquet"

def ingest_hf_final_with_progress():
    if not os.path.exists("data"):
        os.makedirs("data")

    if not os.path.exists(LOCAL_PATH):
        print(f"Downloading dataset (1.3GB) to {LOCAL_PATH}... Please wait.")
        response = requests.get(PARQUET_URL, stream=True)
        with open(LOCAL_PATH, "wb") as f:
            downloaded = 0
            for chunk in response.iter_content(chunk_size=1024*1024): # 1MB chunks
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    print(f"Downloaded {downloaded / (1024*1024):.1f} MB...", end="\r")
                    sys.stdout.flush()
        print("\nDownload complete.")
    else:
        print("Using cached parquet file.")

    print("Reading parquet file...")
    # Use pandas engine to avoid complexity
    df = pd.read_parquet(LOCAL_PATH)
    print(f"Total records: {len(df)}")

    print("Filtering Education documents...")
    edu_mask = (
        df['Ngành'].str.contains('Giáo dục|Đào tạo', case=False, na=False) |
        df['Lĩnh vực'].str.contains('Giáo dục|Đào tạo', case=False, na=False) |
        df['Tiêu đề'].str.contains('Giáo dục|Đào tạo|BGDĐT', case=False, na=False)
    )
    edu_df = df[edu_mask].copy()
    print(f"Found {len(edu_df)} matching records.")

    # General Text Standardizer
    def clean_text(s):
        if not s or pd.isna(s): return ''
        s = str(s).strip()
        if not s: return ''
        return s[0].upper() + s[1:] if len(s) > 1 else s.upper()

    # Robust Date Standardizer using Pandas
    def robust_date_format(series):
        # Handle multiple formats (DD/MM/YYYY, YYYY-MM-DD, etc) natively
        return pd.to_datetime(series, dayfirst=True, errors='coerce').dt.strftime('%d/%m/%Y').fillna('')

    # Standardize Scope
    def standardize_scope(s):
        if not s or pd.isna(s): return 'Toàn quốc'
        s = str(s).strip()
        s_lower = s.lower()
        if s_lower in ('null', 'none', 'nan', ''): return 'Toàn quốc'
        if 'toàn quốc' in s_lower: return 'Toàn quốc'
        if 'địa phương' in s_lower: return 'Địa phương'
        return s.title()

    # Link Standardizer
    def standardize_vbpl_url(url):
        if not url or pd.isna(url): return ''
        url = str(url).strip()
        # Convert old format to new format: https://vbpl.vn/van-ban/chi-tiet/--[ItemID]
        import re
        match = re.search(r"ItemID=([\d\w-]+)", url)
        if match:
            item_id = match.group(1)
            return f"https://vbpl.vn/van-ban/chi-tiet/--{item_id}"
        return url

    # Mapping
    ingest_df = pd.DataFrame()
    ingest_df['title'] = edu_df['Tiêu đề'].apply(clean_text)
    ingest_df['link'] = edu_df['url'].apply(standardize_vbpl_url)
    ingest_df['doc_type'] = edu_df['Loại văn bản'].apply(clean_text)
    ingest_df['doc_number'] = edu_df['Số ký hiệu'].apply(clean_text)
    ingest_df['issue_date'] = robust_date_format(edu_df['Ngày ban hành'])
    ingest_df['effective_date'] = robust_date_format(edu_df['Ngày có hiệu lực'])
    ingest_df['scope'] = edu_df['Phạm vi'].apply(standardize_scope)
    ingest_df['status'] = edu_df['Tình trạng hiệu lực'].apply(clean_text)
    ingest_df['field'] = edu_df['Lĩnh vực']
    ingest_df['content_text'] = edu_df['html_content']
    
    print("Converting HTML to Clean Markdown (markdownify)...")
    def clean_md(html):
        if not html: return ""
        # Strip bold/italic and use ATX style headers (# Header)
        return md(html, strip=['b', 'strong', 'i', 'em'], heading_style="ATX").strip()
        
    ingest_df['content_md'] = edu_df['html_content'].apply(clean_md)
    ingest_df['is_fetched'] = False

    print("Connecting to DB...")
    engine = create_engine(DB_URL)
    with engine.connect() as conn:
        print("Ensuring table exists...")
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS vbpl_db (
                id SERIAL PRIMARY KEY,
                title TEXT,
                link TEXT UNIQUE,
                doc_type TEXT,
                doc_number TEXT,
                issue_date TEXT,
                effective_date TEXT,
                scope TEXT,
                status TEXT,
                field TEXT,
                content_text TEXT,
                content_md TEXT,
                is_fetched BOOLEAN DEFAULT FALSE
            );
        """))
        # Add column if table already exists but doesn't have doc_number
        try:
            conn.execute(text("ALTER TABLE vbpl_db ADD COLUMN IF NOT EXISTS doc_number TEXT"))
        except Exception as e:
            pass
        conn.commit()

    print(f"Ingesting {len(ingest_df)} records into {TABLE_NAME}...")
    ingest_df.to_sql(TABLE_NAME, engine, if_exists='append', index=False)
    print("FINISHED! Check your database now.")

if __name__ == "__main__":
    ingest_hf_final_with_progress()
