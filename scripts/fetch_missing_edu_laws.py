#!/usr/bin/env python3
"""
Fetch missing important education laws from HuggingFace dataset
and insert them into PostgreSQL for subsequent ingestion.
"""
import os
import sys
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from datasets import load_dataset

load_dotenv()

# Database config
db_user = os.getenv("POSTGRES_USER", "")
db_pwd = os.getenv("POSTGRES_PASSWORD", "")
db_host = os.getenv("POSTGRES_HOST", "localhost")
db_port = os.getenv("POSTGRES_PORT", "5432")
db_name = os.getenv("POSTGRES_DB", "vbpl_db")
DB_URL = f"postgresql://{db_user}:{db_pwd}@{db_host}:{db_port}/{db_name}"

# Priority documents to ingest (index in HF dataset)
PRIORITY_INDICES = [
    # Core Laws (Luật)
    30801,  # Luật Giáo dục 43/2019/QH14
    15090,  # Luật Giáo dục nghề nghiệp 74/2014/QH13
    18855,  # Luật Giáo dục đại học 08/2012/QH13
    27634,  # Luật sửa đổi, bổ sung một số điều của Luật Giáo dục đại học 34/2018/QH14
    # Key Decrees (Nghị định) - còn hiệu lực
    1475,   # Nghị định 84/2020/NĐ-CP - Quy định chi tiết một số điều của Luật Giáo dục
    14544,  # Nghị định 141/2013/NĐ-CP - Quy định chi tiết Luật Giáo dục đại học
    10438,  # Nghị định 105/2020/NĐ-CP - Chính sách phát triển giáo dục mầm non
    1981,   # Nghị định 24/2021/NĐ-CP - Quản lý trường mầm non và phổ thông công lập
    2118,   # Nghị định 80/2017/NĐ-CP - Môi trường giáo dục an toàn
    39389,  # Nghị định 81/2021/NĐ-CP - Học phí
    43720,  # Nghị định 125/2024/NĐ-CP - Điều kiện đầu tư giáo dục
    9068,   # Nghị định 20/2014/NĐ-CP - Phổ cập giáo dục
    5241,   # Nghị định 77/2021/NĐ-CP - Phụ cấp thâm niên nhà giáo
    11552,  # Nghị định 73/2015/NĐ-CP - Phân tầng, xếp hạng đại học
    21341,  # Nghị định 141/2020/NĐ-CP - Chế độ cử tuyển dân tộc thiểu số
    51022,  # Nghị định 110/2020/NĐ-CP - Khen thưởng học sinh sinh viên
    44023,  # Nghị định 116/2020/NĐ-CP - Hỗ trợ sinh viên sư phạm
    28782,  # Nghị định 04/2021/NĐ-CP - Xử phạt vi phạm hành chính giáo dục
    34483,  # Nghị định 127/2018/NĐ-CP - Trách nhiệm quản lý nhà nước về giáo dục
    17215,  # Nghị định 86/2021/NĐ-CP - Công dân VN ra nước ngoài học tập
    42619,  # Nghị định 35/2024/NĐ-CP - Nhà giáo nhân dân, Nhà giáo ưu tú
    36195,  # Nghị định 11/2015/NĐ-CP - Giáo dục thể chất trong nhà trường
    34231,  # Nghị định 109/2022/NĐ-CP - Khoa học công nghệ trong đại học
    59888,  # Nghị định 103/2022/NĐ-CP - Trường của cơ quan nhà nước
    22774,  # Nghị định 186/2013/NĐ-CP - Đại học Quốc gia
]


def get_existing_doc_numbers(engine):
    """Get all doc_numbers already in PostgreSQL."""
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT doc_number FROM vbpl_db")).fetchall()
        return {r[0] for r in rows if r[0]}


def insert_document(conn, doc, hf_idx):
    """Insert a single document into PostgreSQL."""
    title = doc.get("Tiêu đề", "")
    so_ky_hieu = doc.get("Số ký hiệu", "")
    ngay_ban_hanh = doc.get("Ngày ban hành", "")
    loai_vb = doc.get("Loại văn bản", "")
    ngay_hieu_luc = doc.get("Ngày có hiệu lực", "")
    pham_vi = doc.get("Phạm vi", "") or "Toàn quốc"
    if pham_vi.strip().lower() in ("null", "none", "nan", ""):
        pham_vi = "Toàn quốc"
    tinh_trang = doc.get("Tình trạng hiệu lực", "")
    nganh = doc.get("Ngành", "")
    linh_vuc = doc.get("Lĩnh vực", "")
    content_md = doc.get("markdown_content", "")

    # Build field_list from ngành + lĩnh vực
    field_list = []
    if nganh:
        field_list.append(nganh)
    if linh_vuc:
        field_list.append(linh_vuc)

    # Build link from HF id
    hf_id = doc.get("id", "")
    link = f"https://vbpl.vn/van-ban/chi-tiet/--{hf_id}"

    # Check if already exists by doc_number
    existing = conn.execute(
        text("SELECT id FROM vbpl_db WHERE doc_number = :dn"),
        {"dn": so_ky_hieu}
    ).fetchone()

    if existing:
        # Update existing record
        conn.execute(text("""
            UPDATE vbpl_db SET
                title = :title,
                link = :link,
                doc_type = :doc_type,
                issue_date = :issue_date,
                effective_date = :effective_date,
                scope = :scope,
                status = :status,
                content_md = :content_md,
                content_text = :content_text,
                field_list = :field_list,
                is_fetched = FALSE
            WHERE doc_number = :doc_number
        """), {
            "title": title,
            "link": link,
            "doc_type": loai_vb,
            "issue_date": ngay_ban_hanh,
            "effective_date": ngay_hieu_luc,
            "scope": pham_vi,
            "status": tinh_trang,
            "content_md": content_md,
            "content_text": content_md,  # fallback
            "field_list": field_list,
            "doc_number": so_ky_hieu,
        })
        print(f"  ✏️  Updated existing: {so_ky_hieu} - {title[:60]}...")
    else:
        # Insert new record
        conn.execute(text("""
            INSERT INTO vbpl_db (
                title, link, doc_type, issue_date, effective_date,
                scope, status, content_md, content_text, field_list,
                doc_number, is_fetched
            ) VALUES (
                :title, :link, :doc_type, :issue_date, :effective_date,
                :scope, :status, :content_md, :content_text, :field_list,
                :doc_number, FALSE
            )
        """), {
            "title": title,
            "link": link,
            "doc_type": loai_vb,
            "issue_date": ngay_ban_hanh,
            "effective_date": ngay_hieu_luc,
            "scope": pham_vi,
            "status": tinh_trang,
            "content_md": content_md,
            "content_text": content_md,
            "field_list": field_list,
            "doc_number": so_ky_hieu,
        })
        print(f"  ➕ Inserted new: {so_ky_hieu} - {title[:60]}...")


def main():
    engine = create_engine(DB_URL)
    ds = load_dataset("doanhieung/vbpl", split="train")

    existing = get_existing_doc_numbers(engine)
    print(f"Existing doc_numbers in DB: {len(existing)}")
    print(f"Priority documents to check: {len(PRIORITY_INDICES)}")
    print()

    inserted = 0
    updated = 0
    skipped = 0

    with engine.connect() as conn:
        for idx in PRIORITY_INDICES:
            if idx >= len(ds):
                print(f"  ⚠️  Index {idx} out of range")
                skipped += 1
                continue

            doc = ds[idx]
            so_ky_hieu = doc.get("Số ký hiệu", "")

            if so_ky_hieu in existing:
                # Update to re-ingest
                insert_document(conn, doc, idx)
                updated += 1
            else:
                insert_document(conn, doc, idx)
                inserted += 1

        conn.commit()

    print(f"\n✅ Done! Inserted: {inserted}, Updated: {updated}, Skipped: {skipped}")
    print("Run 'uv run python src/ingest/main_ingest.py' to chunk and push to Qdrant.")


if __name__ == "__main__":
    main()
