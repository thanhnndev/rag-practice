# Hướng dẫn sử dụng hệ thống

> **Dành cho giám khảo:** Tài liệu này hướng dẫn từng bước để chạy, kiểm tra và đánh giá hệ thống Legal GraphRAG.

---

## Mục lục

1. [Tổng quan](#1-tổng-quan)
2. [Cài đặt & Chạy](#2-cài-đặt--chạy)
3. [Luồng sử dụng qua Web UI](#3-luồng-sử-dụng-qua-web-ui)
4. [Luồng sử dụng qua API](#4-luồng-sử-dụng-qua-api)
5. [Admin Dashboard](#5-admin-dashboard)
6. [GraphRAG Pipeline Setup](#6-graphrag-pipeline-setup)
7. [Observability — Langfuse](#7-observability--langfuse)
8. [Evaluation](#8-evaluation)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Tổng quan

Hệ thống tra cứu văn bản pháp luật giáo dục Việt Nam sử dụng kiến trúc **Triple-Gated Cascading Flow**:

```
User Query → Semantic Router → Agent Loop → GraphRAG (Vector + Neo4j) → LLM Response
```

**Thành phần chính:**
- **Backend:** FastAPI (Python) + LangChain/LangGraph agent
- **Vector DB:** Qdrant (15,662 chunks từ 661 văn bản)
- **Graph DB:** Neo4j (knowledge graph với PART_OF, AMENDS, SUPERSEDES, REVOKES)
- **Cache:** Redis (L1 memory + L2 Redis, hit rate ~76%)
- **Frontend:** Next.js (web chat UI) + Static admin dashboard
- **Observability:** Langfuse (tracing, scoring, cost tracking)

---

## 2. Cài đặt & Chạy

### 2.1 Yêu cầu

| Tool | Version | Kiểm tra |
|------|---------|----------|
| Docker | 24+ | `docker --version` |
| Docker Compose | v2 | `docker compose version` |
| uv | latest | `uv --version` |
| Bun | latest | `bun --version` (cho frontend) |

### 2.2 Clone & cấu hình

```bash
git clone https://github.com/a20-ai-thuc-chien/A20-App-036.git
cd A20-App-036

cp .env.example .env
cp web/.env.example web/.env.local
```

**Tối thiểu cần set trong `.env`:**

| Biến | Mô tả |
|------|-------|
| `OPENAI_API_KEY` | OpenAI API key (GPT-4o cho LLM) |
| `GOOGLE_API_KEY` | Google API key (Gemini Embedding) |
| `POSTGRES_PASSWORD` | Password PostgreSQL |
| `NEO4J_PASSWORD` | Password Neo4j |
| `JWT_SECRET_KEY` | JWT signing key (`openssl rand -hex 32`) |
| `DASHSCOPE_API_KEY` | (optional) DashScope API key cho Qwen |

### 2.3 Chạy hệ thống

```bash
# Dev mode (bind mount, hot-reload)
make dev

# Production mode (no bind mount)
make prod

# Kiểm tra trạng thái
make doctor
make health
```

**Ports:**
| Service | Port | URL |
|---------|------|-----|
| API | 27480 | http://localhost:27480 |
| Web UI | 3000 | http://localhost:3000 |
| Langfuse | 27491 | http://localhost:27491 |
| PostgreSQL | 27438 | — |
| Qdrant | 27453 | http://localhost:27453/dashboard |
| Neo4j | 27487 | http://localhost:27487/browser |
| Redis | 27479 | — |

---

## 3. Luồng sử dụng qua Web UI

### 3.1 Truy cập

Mở trình duyệt: **http://localhost:3000**

### 3.2 Đăng ký & Đăng nhập

1. Vào trang Register → nhập email, password
2. Kiểm tra email để xác thực (hoặc dùng tài khoản test bên dưới)
3. Đăng nhập bằng email + password

### 3.3 Chat

1. Gõ câu hỏi tiếng Việt vào ô input, ví dụ:
   - *"Quy định về học phí đại học công lập?"*
   - *"Luật Giáo dục 2019 có những thay đổi gì?"*
   - *"Điều kiện để được cấp bằng thạc sĩ?"*
2. Hệ thống trả lời kèm **trích dẫn nguồn** (Điều, Khoản, văn bản)
3. Click vào citation để xem chi tiết văn bản gốc

### 3.4 Lịch sử hội thoại

- Sidebar bên trái hiển thị danh sách sessions
- Click vào session cũ để xem lại
- Hệ thống tự động lưu session và messages

---

## 4. Luồng sử dụng qua API

### 4.1 Test Accounts

| Role | Email | Password |
|------|-------|----------|
| Admin | `admin@legalrag.vn` | `admin123` |
| User | `user1@gmail.com` | `user123` |
| User | `user2@gmail.com` | `user123` |
| User | `user3@gmail.com` | `user123` |

> ⚠️ Đổi password trước khi deploy production.

### 4.2 Đăng nhập lấy JWT token

```bash
curl -X POST http://localhost:27480/api/auth/login \
  -d "username=user1@gmail.com&password=user123"
```

Response:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer"
}
```

### 4.3 Chat đồng bộ (sync)

```bash
curl -X POST http://localhost:27480/api/chat \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "Quy định về học phí đại học công lập?"}'
```

### 4.4 Chat streaming (SSE)

```bash
curl -X POST http://localhost:27480/api/chat/stream \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "Quy định về học phí đại học công lập?"}'
```

Response là `text/event-stream` với các event:
- `ping` — heartbeat
- `token` — từng token của response
- `done` — kết thúc

### 4.5 Tạo session

```bash
curl -X POST http://localhost:27480/api/sessions \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"title": "Hỏi về học phí"}'
```

### 4.6 Health check

```bash
curl http://localhost:27480/health    # Health
curl http://localhost:27480/ready     # Readiness
curl http://localhost:27480/live      # Liveness
```

---

## 5. Admin Dashboard

### 5.1 Truy cập

Mở trình duyệt: **http://localhost:27480** (static dashboard) hoặc qua Web UI → Admin

### 5.2 Tính năng

| Tab | Nội dung |
|-----|----------|
| **Users** | Quản lý người dùng: xem, tạo, vô hiệu hóa |
| **API Keys** | Cấp phát, thu hồi API key cho tích hợp |
| **Sessions** | Xem danh sách sessions của tất cả users |
| **Pipeline** | Cấu hình pipeline: GraphRAG, reranker, embedding |
| **Metrics** | Thống kê hệ thống: request count, latency, error rate |
| **Audit Logs** | Nhật ký hoạt động theo request |
| **Evaluation** | Chạy và xem kết quả evaluation |
| **Tracing** | Xem Langfuse traces (nếu cấu hình) |

### 5.3 Screenshots

| Ảnh | Mô tả |
|-----|-------|
| `reports/screenshots/Dashboard.png` | Admin dashboard tổng quan |
| `reports/screenshots/LangfuseHome.png` | Langfuse home page |
| `reports/screenshots/Latency.png` | Langfuse latency analysis |
| `reports/screenshots/Trace&Cost.png` | Trace details & cost tracking |

---

## 6. GraphRAG Pipeline Setup

Sau khi hệ thống chạy, cần setup GraphRAG pipeline theo thứ tự:

```bash
# 1. Tạo schema và indexes trên Neo4j
make neo4j-init

# 2. Migrate documents từ PostgreSQL sang Neo4j
make neo4j-migrate

# 3. Sync chunks từ Qdrant sang Neo4j (PART_OF relationships)
make neo4j-sync

# 4. Extract document-document relationships (AMENDS, BASED_ON, ...)
make neo4j-relationships

# 5. Verify alignment giữa Qdrant và Neo4j
make neo4j-verify
```

**Full pipeline:** `neo4j-init → neo4j-migrate → neo4j-sync → neo4j-relationships → neo4j-verify`

---

## 7. Observability — Langfuse

### 7.1 Khởi động Langfuse

```bash
make langfuse-up
```

Langfuse chạy tại: **http://localhost:27491**

### 7.2 Lấy API Keys

```bash
make langfuse-keys
```

Hoặc vào Langfuse UI → Settings → Projects → API Keys → set `LANGFUSE_PUBLIC_KEY` và `LANGFUSE_SECRET_KEY` trong `.env`.

### 7.3 Xem traces

1. Mở **http://localhost:27491**
2. Vào **Traces** tab
3. Filter theo:
   - `search_legal_knowledge` — agent pipeline traces
   - `agent_stream` — streaming traces
   - `chat_sync` / `chat_stream` — API request traces

### 7.4 Metrics quan trọng

| Metric | Giá trị | Ý nghĩa |
|--------|---------|---------|
| P50 latency | ~10.8s | Median response time |
| P95 latency | ~12.8s | Tail latency |
| Mean latency | ~9.3s | Average (kéo thấp bởi non_legal queries) |
| Cache hit rate | ~76% | L1 + L2 combined |
| Warm cache | 0.0001s | 70,000x speedup |

Chi tiết phân tích: `reports/langfuse-latency-analysis.md`

---

## 8. Evaluation

### 8.1 Chạy retrieval benchmark

```bash
uv run python src/eval/retrieval_benchmark_runner.py
```

Kết quả: Hit@K, MRR trên 34 golden test cases.

### 8.2 Chạy RAGAS evaluation

```bash
uv run python src/eval/ragas_experiment.py
```

Metrics: Faithfulness, Answer Relevancy, Context Precision/Recall.

### 8.3 Chạy Langfuse experiment

```bash
uv run python -c "from src.eval.langfuse_runner import upload_and_run; upload_and_run()"
```

### 8.4 Xem kết quả

| File | Nội dung |
|------|----------|
| `reports/SUMMARY.md` | Executive summary |
| `reports/evaluation-evidence-report.md` | Master report |
| `reports/charts/accuracy-comparison.md` | A/B testing (4-way) |
| `reports/charts/latency-comparison.md` | Latency charts |
| `reports/langfuse-latency-analysis.md` | Trace breakdown |
| `reports/EVAL-REVIEW.md` | Evaluation audit |

---

## 9. Troubleshooting

### Lỗi phổ biến

| Triệu chứng | Nguyên nhân | Giải pháp |
|-------------|------------|-----------|
| `make health` lỗi | API chưa start | `make logs-api` để xem log |
| Neo4j connection refused | Chưa init schema | `make neo4j-init` |
| Qdrant empty | Chưa ingest data | Chạy ingestion pipeline |
| Langfuse không trace | Chưa set API keys | `make langfuse-keys` |
| Cold start chậm (~10s) | PyTorch/reranker load | Bình thường cho query đầu tiên, sau đó ~6-8s |

### Logs

```bash
make logs              # Tất cả logs
make logs-api          # API logs
make logs-service SERVICE=neo4j   # Neo4j logs
```

### Shell access

```bash
make api-shell         # Shell trong API container
make db-shell          # PostgreSQL shell
make neo4j-shell       # Neo4j cypher-shell
make redis-cli         # Redis CLI
```

### Backup & Restore

```bash
make backup            # Backup PostgreSQL
make restore FILE=backup/vbpl_db_20250101_120000.sql
```

---

*Last updated: 17/05/2026*
