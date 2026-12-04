# Kế hoạch tích hợp trường "Số ký hiệu" (Document Symbol Number) vào hệ thống

Tài liệu này mô tả chi tiết kế hoạch các bước tích hợp trường **Số ký hiệu** (tương ứng cột `Số ký hiệu` từ bộ dữ liệu parquet gốc) xuyên suốt qua 3 hệ thống: PostgreSQL, Qdrant và Neo4j.

---

## 🗺️ Quy trình luồng dữ liệu (Data Flow)

```mermaid
graph TD
    A[HuggingFace Parquet] -- 'Số ký hiệu' --> B[(PostgreSQL: vbpl_db)]
    B -- 'doc_number' --> C[Chunking & Embedding]
    C -- Payload Metadata --> D[(Qdrant: legal_docs)]
    B -- Filter by 'doc_number' --> E[Neo4j Migration]
    E -- Node Property --> F[(Neo4j: Document Node)]
```

---

## 📋 Các bước triển khai (Implementation Steps)

### Phase 1: Cập nhật cơ sở dữ liệu PostgreSQL (`vbpl_db`)
- [ ] **Mục tiêu**: Lưu trữ "Số ký hiệu" làm Single Source of Truth cho metadata văn bản.
- [ ] **Công việc cần làm**:
  1. Cập nhật câu lệnh `CREATE TABLE IF NOT EXISTS vbpl_db` trong [hf_full_ingest_v2.py](file:///home/kuokdavinci/A20-App-036/src/ingest/hf_full_ingest_v2.py) để thêm cột `doc_number TEXT`.
  2. Ánh xạ cột `Số ký hiệu` từ DataFrame gốc (đọc từ Parquet) vào trường `doc_number` trong `ingest_df`.
  3. *(Nếu cần)* Viết hoặc chạy một câu lệnh SQL migration nhỏ để cập nhật cột `doc_number` cho các bảng database hiện tại nếu người dùng không muốn reset hoàn toàn dữ liệu.

### Phase 2: Nạp dữ liệu vào Vector Database Qdrant
- [ ] **Mục tiêu**: Đưa trường `doc_number` vào payload metadata của từng chunk để phục vụ lọc/tra cứu sau này.
- [ ] **Công việc cần làm**:
  1. Cập nhật câu lệnh SELECT trong [main_ingest.py](file:///home/kuokdavinci/A20-App-036/src/ingest/main_ingest.py) (dòng 50) để lấy thêm trường `doc_number`.
  2. Bổ sung trường `doc_number` vào dictionary truyền vào hàm `self.chunker.chunk_document` (dòng 75).
  3. Kế thừa cơ chế tự động giải nén metadata `**doc_metadata` trong `md_chunker.py` để trường này tự động có mặt trong payload của Qdrant.

### Phase 3: Di cư và Trích xuất sang Neo4j (Graph Database)
- [ ] **Mục tiêu**: Lưu trữ `doc_number` trên Node `Document` trong Neo4j và hỗ trợ trích xuất/di cư dữ liệu theo số hiệu.
- [ ] **Công việc cần làm**:
  1. Cập nhật câu lệnh SELECT trong [migrate_to_neo4j.py](file:///home/kuokdavinci/A20-App-036/scripts/migrate_to_neo4j.py) để lấy `doc_number` từ PostgreSQL.
  2. Thêm thuộc tính `doc_number: doc.doc_number` vào câu lệnh Cypher khởi tạo Node `Document` (dòng 150).
  3. Cập nhật tham số dòng lệnh (CLI arguments) của `migrate_to_neo4j.py` sử dụng thư viện `argparse` để hỗ trợ cờ lọc `--doc-number` (hoặc `--symbol`). Nếu truyền cờ này, script chỉ lấy và trích xuất tài liệu có số ký hiệu tương ứng sang Neo4j.

---

## 🧪 Kịch bản kiểm thử (Verification Scenario)

1. **Kiểm tra Postgres**:
   - Chạy thử nạp dữ liệu một phần hoặc chạy câu lệnh truy vấn mẫu:
     ```sql
     SELECT id, title, doc_number FROM vbpl_db LIMIT 5;
     ```
2. **Kiểm tra Qdrant**:
   - Kiểm tra xem payload của các chunk được nạp mới có chứa `"doc_number": "..."` hay không.
3. **Kiểm tra Neo4j**:
   - Chạy lệnh di cư thử nghiệm cho một văn bản cụ thể:
     ```bash
     uv run python scripts/migrate_to_neo4j.py --doc-number "05/2019/NQ-HĐND"
     ```
   - Chạy truy vấn Cypher trong Neo4j để kiểm tra sự tồn tại của Node `Document` và các `Chunk` liên quan:
     ```cypher
     MATCH (d:Document {doc_number: "05/2019/NQ-HĐND"})-[:CONTAINS]->(c:Chunk)
     RETURN d, c LIMIT 5;
     ```
