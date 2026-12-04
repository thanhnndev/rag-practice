# Solution

## Overview

Repo hiện tại đã đi từ bản idea sang một backend product có thể vận hành được cho bài toán legal RAG. Trọng tâm là:

- hỏi đáp pháp luật bằng tiếng Việt
- trích dẫn nguồn rõ ràng
- lưu session và audit
- có lớp quản trị và phân quyền
- có khả năng phục vụ cả API sync lẫn streaming

## Implementation

### 1. API and application shell

- FastAPI là entry point ở `src/main.py`.
- App đã có middleware cho request ID, audit logging, JWT context, và rate limiting.
- Có SPA fallback để phục vụ dashboard tĩnh khi file `static/index.html` tồn tại.

### 2. Authentication and access control

- Hỗ trợ đăng ký, đăng nhập JWT, API key, và kiểm tra user đang active.
- Có phân quyền admin qua dependency `require_admin`.
- API key được hash và tra cứu theo `key_hash`, không lưu raw key sau khi phát hành.

### 3. Chat and session workflow

- Chat API hỗ trợ cả response đồng bộ và SSE streaming.
- Session và message được lưu trong PostgreSQL để giữ lịch sử hội thoại theo user.
- Luồng streaming được tách riêng để token được đẩy ra từng phần nhưng vẫn giữ được trạng thái hội thoại.

### 4. Retrieval and answer generation

- Lớp truy hồi kết hợp Qdrant, embedding, và reranker.
- Có hybrid search giữa semantic search và keyword/full-text search.
- Agent dùng tool `search_legal_knowledge` để lấy bằng chứng trước khi sinh câu trả lời.

### 5. Admin and observability

- Admin API quản lý user, API key, metrics, và tracing.
- Audit log lưu theo request để theo dõi hoạt động hệ thống.
- Health endpoints cung cấp trạng thái live/readiness để hỗ trợ vận hành.

## Current Status

- Phần backend lõi đã có đầy đủ khung vận hành.
- Bộ test đang cover auth, admin, chat, audit, health, rate limiting, và serving SPA.
- Một số tài liệu cũ trong repo vẫn mô tả stack prototype; các tài liệu trong `docs/` đã được cập nhật để phản ánh thực trạng code hiện tại.

## Testing

- Unit/integration test suite nằm trong `tests/`.
- Các nhóm test chính:
  - auth và API key
  - admin management
  - chat sync/streaming
  - health/readiness/live
  - rate limiting
  - audit logging
  - SPA serving

## References

- [Architecture blueprint](../architecture/overview.md)
- [Problem statement](problem.md)
- [MVP canvas](mvp.md)
- [FastAPI entry point](../../src/main.py)
- [Auth router](../../src/api/auth_router.py)
- [Chat router](../../src/api/chat_router.py)
- [Admin router](../../src/api/admin_router.py)
- [Retrieval engine](../../src/search/engine.py)
