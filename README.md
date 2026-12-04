# EduRAG — Tra cứu văn bản pháp luật giáo dục Việt Nam

A high-fidelity RAG system for Vietnamese Education Law, powered by LangChain Agent + Hybrid Search (Vector + Graph) + Qdrant.

## Tài liệu & Tham chiếu quan trọng

| Tài nguyên | Đường dẫn | Mô tả |
|-----------|-----------|-------|
| 📘 **Hướng dẫn sử dụng** | [`docs/guide/usage.md`](docs/guide/usage.md) | 9 sections: setup, web UI, API, admin, GraphRAG, Langfuse, eval, troubleshooting |
| 📋 **Docs index** | [`docs/README.md`](docs/README.md) | Thứ tự đọc khuyến nghị cho giám khảo |
| 📊 **Evaluation summary** | [`reports/SUMMARY.md`](reports/SUMMARY.md) | Executive summary — Hit@1, latency, cost, recommendations |
| 📈 **A/B testing (4-way)** | [`reports/charts/accuracy-comparison.md`](reports/charts/accuracy-comparison.md) | test005→test006→test007→test009 (GPT-5.4-mini + Qwen reranker) |
| ⏱️ **Latency analysis** | [`reports/langfuse-latency-analysis.md`](reports/langfuse-latency-analysis.md) | Full Langfuse trace tree, span-level breakdown, cold start analysis |
| 🖼️ **Screenshots** | [`reports/screenshots/`](reports/screenshots/) | Dashboard, Langfuse, Latency, Trace&Cost |
| 🧪 **Test cases** | [`eval-data/cases/`](eval-data/cases/) | 8 test case JSON files (education coverage, RAGAS, retrieval) |
| 📝 **Benchmark results** | [`eval-data/results/`](eval-data/results/) | Unified pipeline, 3-system comparison, performance benchmarks |
| 🔍 **Evaluation report** | [`reports/evaluation-evidence-report.md`](reports/evaluation-evidence-report.md) | Master report — architecture evolution, quantitative/qualitative analysis |
| 📦 **Data inventory** | [`reports/evaluation-data-gathered.md`](reports/evaluation-data-gathered.md) | Catalog of all eval data sources |

## Mục tiêu dự án

Xây dựng hệ thống tra cứu văn bản pháp luật giáo dục Việt Nam thông minh, giúp giảng viên, cán bộ quản lý và người làm công tác giáo dục tra cứu nhanh các quy định, điều khoản áp dụng trong bối cảnh nghiệp vụ cụ thể.

## Vấn đề giải quyết

- **Quá tải thông tin**: Hàng nghìn văn bản pháp luật (thông tư, nghị định, quyết định) chồng chéo, khó lần theo cấu trúc Chương > Mục > Điều > Khoản.
- **Rào cản ngôn ngữ**: Thuật ngữ pháp lý khó đọc, khó hiểu, dễ suy diễn sai.
- **Trễ thông tin**: Người dùng không biết văn bản nào còn hiệu lực, văn bản nào thay thế hoặc bổ sung. 40% không nắm được cập nhật mới.
- **Mất thời gian**: Mất 30-60 phút để tìm một quy định đơn lẻ.

## Tính năng chính

### Người dùng (User)
- **Tra cứu luật giáo dục qua RAG**: Đặt câu hỏi bằng tiếng Việt tự nhiên, hệ thống truy xuất văn bản pháp luật liên quan và sinh câu trả lời kèm trích dẫn nguồn (Điều, Khoản, văn bản).
- **Chat đồng bộ & Streaming**: Hỗ trợ cả API trả lời đồng bộ và SSE streaming real-time.
- **Lịch sử hội thoại**: Tự động lưu session và message theo user, tra cứu lại khi cần.
- **Citation bắt buộc**: Mọi câu trả lời pháp lý đều kèm trích dẫn nguồn rõ ràng, có thể truy vết.

### Quản trị viên (Admin)
- **Quản lý người dùng**: Xem, tạo, vô hiệu hóa tài khoản người dùng.
- **Quản lý API key**: Cấp phát, thu hồi API key cho tích hợp bên thứ ba.
- **Audit log**: Theo dõi toàn bộ hoạt động hệ thống theo request.
- **Giám sát hệ thống**: Health check, metrics, tracing qua Langfuse.

## Architecture

**Triple-Gated Cascading Flow:**

```
User Query → RouteHandler [Gate 1] → Agent Loop [Gate 2] → GraphRAG → Agent Reflection [Gate 3] → Output
```

**Gate 1 — Semantic Routing:**
- `RouteHandler` + `SemanticRouter`: 4 tầng routing (pattern match → OOS → FAQ shortcut → semantic centroid)
- 6 intent classes: `LEGAL_EDU`, `AMBIGUOUS`, `NON_LEGAL`, `CLARIFY`, `CHITCHAT`, `OUT_OF_SCOPE`
- FAQ shortcut (`faq_kb_openai`) cho câu hỏi phổ biến

**Gate 2 — PipelineConfigBuilder + GraphRAG:**
- `PipelineConfigBuilder`: Cấu hình động theo từng query — bật/tắt graph, dynamic top_k (10–30), dynamic weights, skip reranker cho non-legal
- `GraphRAGRetriever`: Hybrid parallel search — Qdrant vector + Neo4j graph → FusionEngine (RRF k=20) → Dedup → Temporal fusion → Neural reranking → MMR diversity

**Gate 3 — Agent Reflection:**
- Tự kiểm tra kết quả retrieval, retry với từ khóa khác nếu rỗng

**Key components:**
- **Agent**: LangChain/LangGraph agent, tool calling, streaming SSE, max 10 turns
- **Guardrails**: Input guardrail (toxicity, injection, OOS) + Output guardrail (citation check, refusal detection, source normalization)
- **Embedding**: 4 providers — OpenAI (`text-embedding-3-small`), Google Gemini, Cohere, HuggingFace
- **Reranker**: 5 backends — Cohere (retry+backoff), Jina, DashScope, OpenAI, VBPL local
- **LLM**: OpenAI GPT-4o / DashScope Qwen
- **Database**: PostgreSQL (auth) + Qdrant (`legal_docs_openai` vector store) + Neo4j (knowledge graph) + Redis (cache)
- **Frontend**: Next.js chat UI (`web/`) + Static dashboard (`static/`)
- **Observability**: Langfuse tracing toàn pipeline (@observe + span_context + scoring)

```
├── main.py                 # Root entrypoint (simple API + dashboard)
├── src/
│   ├── main.py             # Full FastAPI app (all routers, middleware, CORS)
│   ├── agent/              # LangChain agent (LegalAgent, streaming, tools)
│   ├── api/                # API routers (auth, chat, sessions, admin, eval, graphrag)
│   ├── core/               # Cross-cutting concerns (config, auth, logging, guardrails, tracing)
│   ├── db/                 # Database layer (PostgreSQL models & schemas)
│   ├── services/           # Core service drivers (Embedder, Reranker, SemanticRouter)
│   ├── graphrag/           # GraphRAG engine (Retriever, FusionEngine, Cache, Benchmark)
│   ├── ingest/             # Data ingestion pipeline (HTML chunking, HF loader)
│   ├── neo4j/              # Neo4j connection & indexes
│   ├── search/             # Legacy retrieval engine (fallback)
│   ├── eval/               # Evaluation framework (RAGAS, LLM Judge, benchmark runners)
│   └── seed_data.py        # Admin user seeder
├── web/                    # Next.js chat UI (frontend)
├── static/                 # Static admin dashboard (index.html)
├── docs/                   # Project documentation (see docs/README.md)
│   ├── overview/           # Problem, solution, MVP canvas
│   ├── architecture/       # System design, retrieval, ingestion, schema, production
│   ├── guide/usage.md      # Full usage guide for evaluators (9 sections)
│   ├── reference/          # API endpoints, UI/UX guidelines
│   ├── design/             # Frontend research, scope, recommendation
│   └── archive/            # Deprecated / historical documents
├── reports/                # Evaluation & analysis reports (see reports/README.md)
│   ├── SUMMARY.md          # Executive summary for evaluators
│   ├── evaluation-evidence-report.md   # Master report
│   ├── langfuse-latency-analysis.md    # Trace breakdown, cold start analysis
│   ├── charts/             # A/B testing (4-way), latency, accuracy
│   └── screenshots/        # Dashboard, Langfuse, latency, trace/cost
├── eval-data/              # Evaluation datasets & benchmark results
│   ├── cases/              # 8 test case JSON files
│   └── results/            # Benchmark reports (unified pipeline, 3-system comparison)
├── tests/                  # Pytest test suite (37 files)
├── scripts/                # Utility scripts (Neo4j ops, backup, report generation)
├── Dockerfile              # Production Dockerfile
├── .env.example            # API, Docker, and infrastructure environment template
└── web/.env.example        # Next.js frontend environment template
```

## Getting Started

### 1. Clone and setup

```bash
git clone <repo-url>
cd <repo>
```

### 2. Configure environments

```bash
cp .env.example .env
cp web/.env.example web/.env.local
```

Edit `.env` for the API, Docker Compose services, ingestion scripts, and GraphRAG infrastructure. Edit `web/.env.local` for the Next.js app.

Minimum API/infra variables to review:

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` | OpenAI API key (for GPT-4o) |
| `ANTHROPIC_API_KEY` | Anthropic API key (optional, for Claude) |
| `GOOGLE_API_KEY` | Google API key (for Gemini Embedding) |
| `DASHSCOPE_API_KEY` | Dashscope API key (optional, for Qwen) |
| `POSTGRES_PASSWORD` | PostgreSQL password |
| `NEO4J_PASSWORD` | Neo4j password |
| `JWT_SECRET_KEY` | JWT signing key (`openssl rand -hex 32`) |
| `SMTP_HOST` | SMTP host; leave empty to disable email sending in local dev |
| `APP_BASE_URL` | Public frontend URL used in email verification links |
| `EMBEDDING_MODEL` | Embedding provider: `OPENAI` (Docker default), `GOOGLE`, `HF`, or `COHERE` |
| `RERANKER_TYPE` | Reranker provider: `COHERE` (Docker default), `DASHSCOPE`, `JINA`, `OPENAI`, `VBPL`, or `LOCAL` |
| `HF_TOKEN` | Optional Hugging Face token |
| `SEED_ADMIN_EMAIL` | Admin email for auto-seeded account (default: `admin@legalrag.vn`) |
| `SEED_ADMIN_PASSWORD` | Admin password for first login (set in production; random generated in dev) |

Minimum web variables to review:

| Variable | Description |
|---|---|
| `NEXT_PUBLIC_API_URL` | Browser-visible backend URL, usually `http://localhost:27480` in local dev |
| `JWT_SECRET_KEY` | Server-only Next.js JWT secret; keep it aligned with the API secret when sharing tokens |
| `PORT` | Next.js dev/start port, default `3000` |

### 3. Run with Docker (recommended)

```bash
# Check local tools, env file, and service status first
make doctor

# Dev with CPU (bind mount for hot-reload)
make dev

# Dev with GPU
make dev-gpu

# Production (no bind mount)
make prod

# Staging server
make staging
```

Useful operations:

```bash
# Check local tools, env file, and service status
make doctor

# Check API health
make health

# Follow logs
make logs
make logs-api
make logs-service SERVICE=neo4j

# Rebuild/recreate
make rebuild
make rebuild-no-cache SERVICE=api-cpu
make recreate

# Shells
make api-shell
make db-shell
make neo4j-shell
make redis-cli
```

The API starts on `http://localhost:27480`. On first run, it:
1. Waits for PostgreSQL to be ready
2. Initializes system tables (Users, Sessions, Audit)
3. Connects to Qdrant, Neo4j, and Redis through Docker service hostnames

> **First Run Notes:**
> - **Startup takes 2–5 minutes** — model preload, DB init, and Langfuse initialization happen on first boot. The API won't serve requests until `MODEL_PRELOAD_REQUIRED` models are loaded.
> - **Langfuse is separate** — run `make langfuse-up` after `make dev` to start observability (ClickHouse + MinIO + Langfuse UI at `http://localhost:27491`).
> - **Email verification disabled by default** — `SMTP_HOST` is empty in local dev. Verification emails won't send; use seed accounts to log in directly.
> - **Neo4j needs setup** — after first start, run the GraphRAG pipeline: `make neo4j-init → make neo4j-migrate → make neo4j-sync → make neo4j-relationships`.
> - **GraphRAG endpoints** — `/graphrag/*` routes are only available on the root `main.py` entrypoint (when `GRAPHRAG_ENABLED=true`), NOT on `src/main.py`.

> **Hướng dẫn sử dụng đầy đủ (9 sections):** [`docs/guide/usage.md`](docs/guide/usage.md) — cài đặt, web UI, API, admin, GraphRAG setup, Langfuse, evaluation, troubleshooting.

## Docs Map

Toàn bộ tài liệu được tổ chức tại `docs/` — xem `docs/README.md` để biết thứ tự đọc khuyến nghị cho giám khảo.

| Thư mục / File | Nội dung |
|---|---|
| `docs/overview/` | **Tổng quan dự án** — problem, solution, MVP canvas |
| `docs/guide/usage.md` | **Hướng dẫn sử dụng đầy đủ** — 9 sections: setup, web UI, API, admin, GraphRAG pipeline, Langfuse, evaluation, troubleshooting |
| `docs/architecture/overview.md` | **Kiến trúc tổng thể** — Triple-Gated flow, components |
| `docs/architecture/retrieval-pipeline.md` | **Chi tiết retrieval** — 3-Gate, RRF, 5 rerankers, FAQ |
| `docs/architecture/ingestion-pipeline.md` | **Chi tiết ingestion** — chunking, 4 embedders, Qdrant |
| `docs/architecture/database-schema.md` | **Database schema** — PostgreSQL, Qdrant, Neo4j, Redis |
| `docs/architecture/production.md` | **Production guide** — singleton, fallback, cache, eval |
| `docs/reference/api.md` | **API endpoints** — đầy đủ routers, methods, auth |
| `docs/reference/ui.md` | **UI/UX guidelines** — design tokens, components |
| `docs/design/` | **Thiết kế frontend** — research, scope, recommendation |
| `docs/archive/` | **Lưu trữ** — kế hoạch cũ, deprecated documents |

Báo cáo evaluation & phân tích tại `reports/` — xem `reports/README.md` để biết index đầy đủ.

### 4. Run the web app

The frontend is a Next.js app using Bun. You can run it from the repository root:

```bash
make web-install
make web-dev
```

Additional web commands:

```bash
make web-build
make web-start
make web-lint
make web-test-e2e
```

The web app defaults to `http://localhost:3000` and talks to the API at `http://localhost:27480`.

### 5. Run locally (without Docker)

```bash
uv sync

# Ensure PostgreSQL, Qdrant, Neo4j, and Redis are running, then:
python main.py                  # Simple API (port from FASTAPI_HOST env)
# or:
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080  # Full API with all routers
```

Project rules require `uv run` for Python scripts and tools.

## Entrypoints

Repo có 2 entrypoint chính:
- `main.py`: entrypoint “simple” (phù hợp dev nhanh / tương thích), dùng trong nhiều lệnh Docker/Makefile.
- `src/main.py` (`uvicorn src.main:app`): FastAPI app đầy đủ, include toàn bộ routers (`/api/*`, `/graphrag/*`, health checks, admin/tools/eval).

Nếu bạn cần đầy đủ endpoints/routers, ưu tiên chạy `uv run uvicorn src.main:app ...`.

## Neo4j / GraphRAG Operations

```bash
# Create/verify Neo4j schema and indexes
make neo4j-init

# Populate and align the knowledge graph (scripts/neo4j/)
make neo4j-migrate
make neo4j-sync
make neo4j-verify
```

The Makefile runs these through `uv run` with the minimal tool dependencies needed for each operation.

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/api/chat` | JWT | Chat (synchronous) |
| POST | `/api/chat/stream` | JWT | Chat (streaming SSE) |
| POST | `/api/auth/register` | — | Register new user |
| GET | `/api/auth/verify-email` | — | Verify email token |
| POST | `/api/auth/login` | — | Login, returns JWT |
| GET | `/api/auth/me` | JWT | Current user info |
| POST | `/api/sessions` | JWT | Create chat session |
| GET | `/api/sessions` | JWT | List chat sessions |
| GET | `/health` | — | Health check |
| GET | `/ready` | — | Readiness check |
| GET | `/live` | — | Liveness check |
| GET | `/api/admin/...` | Admin | Pipeline, user, key, metric, and audit management |
| GET | `/api/tools` | — | Tool discovery |

## Test Accounts

Seeded via `uv run scripts/seed_db.py` (auto-run on first startup):

| Role | Email | Password |
|---|---|---|
| Admin | `admin@legalrag.vn` | `admin123` |
| User | `user1@gmail.com` | `user123` |
| User | `user2@gmail.com` | `user123` |
| User | `user3@gmail.com` | `user123` |

> **Important:** Change passwords before production deployment.

## Default Admin User

A default admin account is created automatically on first startup:

| Field | Value |
|---|---|
| Email | `admin@legalrag.vn` |
| Password | `admin123` (or set via `SEED_ADMIN_PASSWORD` env) |

> **Important:** Set `SEED_ADMIN_PASSWORD` in production. Change the password after your first login.

## Embedding Models

The system supports multiple embedding providers, configured via `EMBEDDING_MODEL`:

| Value | Model | Best for |
|---|---|---|
| `GOOGLE` | `gemini-embedding-001` | High throughput, low latency |
| `OPENAI` | `text-embedding-3-*` | Simple setup, good general performance |
| `HF` | `mainguyen9/vietlegal-harrier-0.6b` | Domain-specific (Vietnamese law), better semantic accuracy |

When using `HF`, set `HF_DEVICE=cuda` for GPU or `HF_DEVICE=cpu` for CPU-only.

## Evaluation

Evaluation framework tại `src/eval/` và `reports/`:

- **Retrieval benchmark**: Hit@K, MRR trên 34 golden test cases (testv10).
- **RAGAS evaluation**: Faithfulness, Answer Relevancy, Context Precision/Recall.
- **LLM Judge**: Single-Prompt Judge (GPT-4o-mini) cho generation quality.
- **Agent pipeline latency**: `search_legal_knowledge` trace từ Langfuse.
- **A/B comparison**: 4-way experiment (test005→test006→test007→test009) trên Langfuse — `reports/charts/accuracy-comparison.md`.

```bash
# Run retrieval benchmark
uv run python src/eval/retrieval_benchmark_runner.py

# Run RAGAS evaluation
uv run python src/eval/ragas_experiment.py

# Run full Langfuse experiment
uv run python -c "from src.eval.langfuse_runner import upload_and_run; help(upload_and_run)"
```

Kết quả: `reports/evaluation-evidence-report.md` (master report) và `reports/charts/`.

Xem thêm: `reports/evaluation-data-gathered.md` cho catalog đầy đủ. Chi tiết latency phân tích tại `reports/langfuse-latency-analysis.md`.

## Testing

```bash
uv run pytest tests/ -v
```

For frontend checks:

```bash
make web-lint
make web-test-e2e
```
