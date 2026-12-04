# Database Schema & Data Models

## 1. Relational Database (PostgreSQL)
Quản lý người dùng, phiên hội thoại và metadata nguồn.

### Core Tables:
- **`users`**: Quản lý tài khoản (email, password_hash, role, active, verified).
- **`chat_sessions`**: Lưu trữ hội thoại theo user (title, created_at, updated_at).
- **`chat_messages`**: Lưu chi tiết từng tin nhắn (role, content, tool_calls JSON).
- **`audit_logs`**: Nhật ký hoạt động (request_id, method, path, status, duration, user_id).
- **`api_keys`**: API keys đã hash (user_id, key_hash, name, is_active).

## 2. Vector Database (Qdrant)

### Collection: `legal_docs_openai` (mặc định, cho OpenAI embedding 1536d)
Lưu tri thức đã vector hóa từ văn bản pháp luật.

- **Vector Size**: 1536 (mặc định, configurable qua `QDRANT_VECTOR_SIZE`)
- **Distance**: Cosine
- **Hybrid Search**: vector + BM25 fulltext (qua `MatchText` filter)

### Payload Structure:
```json
{
  "content": "Nội dung Điều/Khoản luật...",
  "doc_id": "UUID từ VBPL",
  "title": "Tên văn bản pháp luật",
  "link": "https://vbpl.vn/van-ban/chi-tiet/--175024",
  "status": "Còn hiệu lực",
  "effective_date": "15/02/2025",
  "relations": [
    {"link": "...", "type": "BASED_ON", "title": "..."}
  ]
}
```

**Lưu ý**: Qdrant KHÔNG có `document_number`, `doc_type`, `article`, `topic`, `province`, `authority`, `education_level`.

### Collection: `faq_kb_openai` (FAQ shortcuts — primary)
FAQ collection chính, chứa 15+ câu FAQ phổ biến (thông tin trường, tuyển sinh, học phí). Dùng OpenAI embedding.

Khi dùng local embedding, fallback sang `faq_kb`.

| Field | Description |
|---|---|
| `query` | Câu hỏi gốc |
| `answer` | Câu trả lời mẫu |
| `category` | Danh mục FAQ |

### Collection: `legal_docs_openai` (primary)
Collection chính khi dùng OpenAI embedding (`text-embedding-3-small`, 1536 dimensions). Đây là mặc định của hệ thống.

Khi dùng local embedding (HF/local reranker), fallback sang `legal_docs`.

## 3. Graph Database (Neo4j)

### Node: `Document`
```json
{
  "id": "doc_123",
  "title": "Nghị định 123/2024/NĐ-CP",
  "doc_type": "Nghị định",
  "year": 2024,
  "status": "Còn hiệu lực",
  "effective_date": "2024-06-01"
}
```

### Node: `Chunk`
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "content": "Điều 12. Quyền của giảng viên...",
  "breadcrumb": "[Nghị định 123/2024/NĐ-CP] > Điều 12"
}
```

### Relationships:
| Type | Mô tả |
|---|---|
| `PART_OF` | Chunk → Document |
| `BASED_ON` | Văn bản dựa trên văn bản khác |
| `AMENDS` | Văn bản sửa đổi văn bản khác |
| `SUPERSEDES` | Văn bản thay thế văn bản cũ |
| `REVOKES` | Văn bản bãi bỏ văn bản khác |

**Lưu ý**: Relationship types chưa đầy đủ trong DB hiện tại. Cần chạy script để populate.

## 4. Cache Layer (Redis)

### GraphRAG Cache
- **Key format**: `graphrag:{md5(normalized_query)}:{target_date}`
- **Scope**: Query results after fusion, before reranker
- **TTL**: 300 giây (L2)

### Langfuse Queue
- Shared Redis instance cho Langfuse event queue

## 5. Storage Principles
- **PostgreSQL**: Single source of truth cho user, session, audit
- **Qdrant**: Read-optimized vector store cho retrieval
- **Neo4j**: Knowledge graph cho document relationships
- **Redis**: Cache + queue, stateless

---

*Cập nhật lần cuối: 14/05/2026*
