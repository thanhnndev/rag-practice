# Ingestion Pipeline Detail (Structure-aware)

## 1. Overview
Luồng xử lý dữ liệu chịu trách nhiệm chuyển đổi văn bản pháp luật từ nguồn thô (Markdown/HTML/JSON) sang dạng vector tối ưu cho tìm kiếm, đồng thời bảo toàn cấu trúc phân cấp.

## 2. Data Sources
- **HuggingFace**: Dataset `doanhieung/vbpl` — Vietnamese Legal Document collection
- **VBPL Crawler**: `https://vbpl.vn` — Official Gazette of Vietnam (configurable search params)
- **Qdrant seeding**: FAQ shortcuts từ `seed_faq_collection.py`

## 3. Technical Workflow

1. **Source Discovery**: Đọc dữ liệu từ HuggingFace (`hf_ingestor.py`) hoặc VBPL crawler.
2. **Structure Analysis**:
   - Nhận diện tiêu đề Chương, Điều, Khoản từ Markdown.
    - Sử dụng `MarkdownLegalChunker` (Markdown) hoặc `LegalHTMLChunker` (HTML) để phân tách.
3. **Context Injection (Breadcrumbs)**:
   - Mỗi chunk được chèn metadata: `[Tên văn bản] > Điều X > Khoản Y`.
   - Mục tiêu: Giúp Vector Search nhận diện thực thể văn bản ngay cả khi query từ khóa chung.
4. **Granular Chunking**:
   - Kích thước: **500 ký tự**.
    - Overlap: **120 ký tự** (Markdown) hoặc **50 ký tự** (HTML).
   - `doc_id` được sinh deterministic (MD5 của title + nội dung gốc).
5. **Vectorization** (theo `EMBEDDING_MODEL` trong `.env`):
    - `OPENAI`: `text-embedding-3-small`, 1536d (API)
   - `GOOGLE`: `gemini-embedding-001` (API)
   - `COHERE`: `embed-multilingual-v3.0` (API)
   - `HF`: `mainguyen9/vietlegal-harrier-0.6b` (local, CPU/GPU)
6. **Graph Population**:
    - Scripts: `scripts/neo4j/migrate_to_neo4j.py`, `scripts/neo4j/sync_qdrant_to_neo4j.py`, `scripts/neo4j/init_graph_schema.py`
   - Tạo Document node + Chunk node + relationships

## 4. Storage Targets

| Target | Collection/DB | Purpose |
|---|---|---|
| Qdrant | `legal_docs_openai` | Vector store cho retrieval |
| Qdrant | `faq_kb_openai` | FAQ shortcut collection |
| Neo4j | `neo4j` | Knowledge graph |
| PostgreSQL | `vbpl_db` | Metadata staging |

## 5. Payload Fields in Qdrant

| Field | Type | Ví dụ |
|---|---|---|
| `content` | string | "Điều 12. Quyền của giảng viên..." |
| `doc_id` | string | MD5 UUID |
| `title` | string | "Nghị định 123/2024/NĐ-CP" |
| `link` | string | "https://vbpl.vn/..." |
| `status` | string | "Còn hiệu lực" |
| `effective_date` | string | "15/02/2025" |
| `relations` | array | `[{"link": "...", "type": "BASED_ON", "title": "..."}]` |

**Qdrant KHÔNG có**: `document_number`, `doc_type`, `article`, `topic`, `province`, `authority`, `education_level`.

---

*Cập nhật lần cuối: 16/05/2026*
