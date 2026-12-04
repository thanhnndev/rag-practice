# 📄 Kế hoạch Tối ưu hóa Trích xuất Tri thức & Đồng bộ hóa Chunking (Qdrant & Neo4j)

Tài liệu này vạch ra kế hoạch chi tiết để tối ưu hóa chiến lược trích xuất dữ liệu sang Neo4j, khắc phục lỗi giới hạn 10 Điều và đồng bộ hóa ID định danh tuyệt đối với Qdrant.

---

## 1. Mục tiêu (Objectives)
1. **Bảo toàn 100% thông tin pháp lý**: Loại bỏ hoàn toàn việc giới hạn cứng `articles[:10]` trong Neo4j.
2. **Đồng bộ hóa tuyệt đối (O(1) Alignment)**: Tái sử dụng `MarkdownChunker` của Qdrant trong Neo4j và sinh ID bằng mã băm MD5 nhất quán. Từ đó, mỗi chunk trong Qdrant và node trong Neo4j có **ID giống hệt nhau**.
3. **Mở rộng biểu diễn Đồ thị**: Tạo quan hệ trực tiếp `(Document)-[:HAS_ARTICLE]->(Article)` giúp truy vấn và lọc sâu hơn.

---

## 2. Kịch bản Thiết kế (Design Specification)

```mermaid
graph LR
    subgraph Qdrant Vector Store
        Q[Chunk Point ID: UUID]
    end
    subgraph Neo4j Graph Database
        D[Document Node] -- :HAS_ARTICLE --> A[Article Node]
        C[Chunk Node ID: UUID] -- :PART_OF --> A
    end
    Q -. "ID khớp nhau tuyệt đối" .-> C
```

---

## 3. Các bước Triển khai chi tiết (Implementation Steps)

### Bước 1: Sửa đổi `scripts/migrate_to_neo4j.py` để tái sử dụng `MarkdownChunker`
- Import lớp `MarkdownChunker` từ `src.ingest.md_chunker`.
- Khởi tạo `self.chunker = MarkdownChunker()` trong hàm khởi tạo của `OptimizedMigrationPipeline`.
- Cập nhật hàm `extract_chunks_from_content` để gọi trực tiếp `self.chunker.chunk_document`.

### Bước 2: Đồng nhất hóa hàm sinh ID Chunk
- Cập nhật hàm sinh ID trong Neo4j để sử dụng thuật toán băm nội dung giống hệt `main_ingest.py`:
  ```python
  import hashlib
  import uuid
  
  def generate_deterministic_id(text_content: str) -> str:
      m = hashlib.md5()
      m.update(text_content.encode('utf-8'))
      return str(uuid.UUID(m.hexdigest()))
  ```
- Sử dụng ID này cho cả Node `:Chunk` trong Neo4j để đảm bảo ánh xạ trùng khớp hoàn hảo với điểm vector trong Qdrant.

### Bước 3: Tạo mối quan hệ trực tiếp `(:Document)-[:HAS_ARTICLE]->(:Article)`
- Trong hàm `_create_article_batch`, cập nhật câu lệnh Cypher để bổ sung liên kết trực tiếp từ Node `:Document` đến `:Article`:
  ```cypher
  UNWIND $articles AS art
  MERGE (a:Article {number: art.number, doc_id: art.doc_id})
  SET a += {
      title: art.title,
      doc_number: art.doc_number,
      created_at: toString(datetime())
  }
  WITH art
  MATCH (d:Document {id: art.doc_id})
  MERGE (d)-[:HAS_ARTICLE]->(a)
  ```

### Bước 4: Kiểm tra và đánh giá hiệu năng (Verification)
- Chạy thử nghiệm di cư mẫu cho tài liệu `13/2022/NQ-HĐND`.
- Thực thi truy vấn kiểm chứng sự trùng khớp ID giữa Qdrant và Neo4j.

---

*Kế hoạch được lập ngày 07/05/2026 bởi Antigravity*
