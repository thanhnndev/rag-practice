# Hệ thống Legal AI — Kiến trúc Production

Tài liệu này mô tả kiến trúc hiện tại của hệ thống GraphRAG + Legal Agent, bao gồm luồng xử lý, các thành phần chính, cơ chế mở rộng và hệ thống đánh giá.

> Thông số mô hình/thành phần có thể thay đổi theo `.env`. Tài liệu này phản ánh code thực tế.

## 1. Sơ đồ luồng xử lý (Triple-Gated Cascading Flow)

```mermaid
graph TD
    A[Người dùng] --> B[FastAPI /api/chat/stream]
    B --> C{RouteHandler}
    C -- "Pattern match / FAQ / Semantic" --> D[RouteHandler.handle()]
    D -- "Legal Edu query" --> E[LegalAgent ReAct Loop]
    D -- "FAQ shortcut" --> F[Trả lời FAQ ngay]
    D -- "Chitchat/OOS" --> G[Phản hồi nhanh]
    E --> H{Agent tool call?}
    H -- "Cần tra cứu" --> I[Tool: search_legal_knowledge]
    I --> J[PipelineConfigBuilder]
    J --> K[GraphRAGRetriever]
    K --> L[Parallel Execution]
    L --> M[Vector Search - Qdrant]
    L --> N[Graph Traversal - Neo4j]
    M --> O[FusionEngine: RRF + Dedup]
    N --> O
    O --> P[Reranker (Cohere/Jina/DashScope/OpenAI)]
    P --> Q[Agent Reflection]
    Q -- "Kết quả rỗng" --> R[Ghi nhận & Retry]
    R --> E
    Q -- "Có kết quả" --> S[LLM sinh response]
    S --> T[SSE Streaming Output]
    H -- "Đã đủ" --> T
    K -. "Fallback" .-> U[Legacy Vector Engine]
    U --> T
```

### Chi tiết các bước:

1. **RouteHandler — 4 tầng routing**: (1) Pattern legal đặc thù → LEGAL, (2) OOS keyword → soft-OOS, (3) FAQ match (score > 0.85) → FAQ shortcut, (4) Semantic Router centroid → LEGAL/AMBIGUOUS/OOS.

2. **SemanticRouter — 6 intent classes**: `LEGAL_EDU`, `AMBIGUOUS`, `NON_LEGAL`, `CLARIFY`, `CHITCHAT`, `OUT_OF_SCOPE`. Dual approach: ~30‑40 regex patterns + centroid semantic matching.

3. **PipelineConfigBuilder — Cấu hình động**: Dựa vào `intent`, `confidence`, `ambiguity` để quyết định:
   - `_should_use_graph()` — bật/tắt Neo4j traversal
   - `_dynamic_top_k()` — 10–30 documents
   - `_dynamic_weights()` — vector/graph weight theo intent
   - `_should_rerank()` — skip reranker cho chitchat/OOS
   - `_should_use_relationships()` — bật relationship expansion

4. **GraphRAGRetriever — Hybrid Parallel**: Qdrant vector + Neo4j graph chạy song song → FusionEngine RRF (k=20) → Dedup (TF-IDF + cosine) → Temporal fusion → Neural reranking → MMR diversity (max 3 snippets/doc).

5. **Agent Reflection — Self-correction**: Agent kiểm tra kết quả retrieval. Nếu rỗng, ghi nhận lỗi và đổi từ khóa trong turn tiếp theo.

## 2. Các thành phần chính (Core Components)

### 2.1 Agent Layer (`src/agent/`)

| Thành phần | File | Chức năng |
|---|---|---|
| `LegalAgent` | `agent.py:80` | Multi-turn LLM agent, 3–10 turns, tool calling. `SYSTEM_PROMPT` (behavior rules) + `RESPONSE_PROMPT` (formatting instructions injected after tool result) |
| `agent_stream_generator` | `streaming.py:148` | Async generator SSE streaming, tool call events. Injects `RESPONSE_PROMPT` after tool results |
| `tools.py` | `tools.py:538` | Tool schema + execution: `search_legal_knowledge`. Context format gồm TITLE \| SOURCE \| STATUS, URL, CONTENT (trim 1000 chars) |
| `sessions.py` | `sessions.py` | Session/message CRUD via SQLAlchemy |

**Models hỗ trợ**: OpenAI GPT (`gpt-4o`, `gpt-4o-mini`) và DashScope Qwen (`qwen-max`).

### 2.2 GraphRAG Pipeline (`src/graphrag/`)

| Thành phần | File | Chức năng |
|---|---|---|
| `GraphRAGRetriever` | `retriever.py:82` | Orchestrator retrieval pipeline |
| `FusionEngine` | `fusion_engine.py:37` | RRF fusion, dedup, temporal fusion |
| `PipelineConfigBuilder` | `pipeline_builder.py:145` | Dynamic config từ query features |
| `GraphRAGConfig` | `config.py:13` | Dataclass điều khiển pipeline behavior |
| `CacheManager` | `cache_manager.py:41` | L1 in-memory + L2 Redis cache |
| `TemporalRetriever` | `temporal_retriever.py:34` | Temporal reasoning, amendment chain |
| `PerformanceMonitor` | `performance_monitor.py:51` | Per-step timing, bottleneck detection |
| `BenchmarkSuite` | `benchmark_suite.py:47` | Benchmark runner |

### 2.3 Services Layer (`src/services/`)

| Thành phần | File | Chức năng |
|---|---|---|
| `EmbedderManager` | `embedder.py:285` | Singleton: OpenAI/Google/Cohere/HF embedding |
| `RerankerManager` | `reranker.py:354` | Singleton: Cohere/Jina/DashScope/OpenAI/VBPL reranker |
| `SemanticRouter` | `semantic_router.py:25` | 6 intent classes, rule-based + centroid |
| `RouteHandler` | `route_handler.py:16` | Orchestrator pre-agent routing |
| `QueryRewriter` | `query_rewriter.py:9` | Normalize query, strip filler words |
| `QdrantStore` | `vector_store.py:8` | Qdrant client wrapper |
| `FAQStore` | `faq_store.py:10` | FAQ collection lookup |
| `QueryFilterExtractor` | `query_analyzer.py:14` | Metadata extraction (doc_type, scope, status, year, doc_id). Scope normalization: tự động generate variant formats (Tỉnh prefix, Thành Phố prefix, dash variants). Scope là should (boost) không phải must (filter) — văn bản quốc gia vẫn xuất hiện |

### 2.4 Singleton Model Managers

#### EmbedderManager
Quản lý duy nhất một embedder theo `EMBEDDING_MODEL`:
- `OPENAI` (mặc định): `text-embedding-3-small`, 1536 dimensions
- `GOOGLE`: `gemini-embedding-001`, configurable dimensions
- `COHERE`: `embed-multilingual-v3.0`
- `HF`: `mainguyen9/vietlegal-harrier-0.6b` (local, CPU/GPU)

#### RerankerManager
Quản lý duy nhất một reranker theo `RERANKER_TYPE`:
- `COHERE` (mặc định): `rerank-multilingual-v3.0` — retry 3 lần + exponential backoff khi 429
- `JINA`: `jina-reranker-v2-base-multilingual`
- `DASHSCOPE`: `qwen3-rerank`
- `OPENAI`: `gpt-4o-mini` (LLM-as-reranker)
- `VBPL`: local CrossEncoder (GPU/CUDA)

### 2.5 Core Infrastructure (`src/core/`)

| Thành phần | File | Chức năng |
|---|---|---|
| `config.py` | 162 lines | Centralized env var parsing |
| `langfuse_tracing.py` | 293 lines | Langfuse SDK wrapper, span context |
| `tracing.py` | 176 lines | TracingTimer, pipeline metadata |
| `auth.py` | 212 lines | JWT, password hashing, auth deps |
| `logging.py` | 154 lines | Structured JSON logging |
| `middleware.py` | 151 lines | RequestID, audit, JWT context |
| `limiter.py` | 44 lines | SlowAPI rate limiter |

## 3. Quản lý Cache

Hệ thống sử dụng `CacheManager` (`src/graphrag/cache_manager.py:41`) với 2 tầng:

| Tầng | Storage | Dung lượng | TTL |
|---|---|---|---|
| L1 | In-memory dict | 1,000 entries | 60 giây |
| L2 | Redis | Unlimited | 300 giây |

**Cache key v2**: MD5 hash của query đã chuẩn hóa (loại bỏ tham số chiến lược). Fuzzy cache: embedding cosine > 0.95 cho query tương tự ngữ nghĩa.

## 4. Observability

### Langfuse Tracing
- `@observe` decorator + `span_context()` wrapper trên toàn pipeline
- Auto-tracing qua `langfuse.openai` cho OpenAI calls
- `score_trace()` / `score_current_span()` cho evaluation scores
- `inject_pipeline_metadata()` — full timing + pipeline decisions
- Project: `luat-giao-duc-agent`

### TracingTimer
Per-stage timing (routing → vector → graph → fusion → rerank → agent), bottleneck detection, cache hit rate.

## 5. Hệ thống Đánh giá (Evaluation)

### 5.1 Test Cases
- **34 filtered cases** (sau lọc từ 50, loại bỏ 16 cases score < 0.035)
- Lưu tại `eval-data/cases/education_graphrag_coverage_50.json`
- Mỗi case có: `relative_chunks` (chunk IDs), `expected_citations`, `expected_chunk_titles`
- Expected answers sinh bằng GPT-4o-minh, không hardcode Điều/Khoản

### 5.2 Metrics

| Metric | Loại | Mô tả |
|---|---|---|
| Faithfulness | LLM Judge | Câu trả lời có đúng với context không |
| Answer Relevancy | LLM Judge | Câu trả lời có liên quan đến câu hỏi không |
| Context Precision | LLM Judge | Context có chứa thông tin cần thiết không |
| Context Recall | LLM Judge | Context có thiếu thông tin không |
| Citation Accuracy | LLM Judge | Trích dẫn có đúng không |
| Citation Chunk Precision | Chunk-based | Tỷ lệ chunk model cite có trong ground truth |
| Citation Chunk Recall | Chunk-based | Tỷ lệ ground truth chunk được model cite |
| Citation Hallucination Rate | Chunk-based | Tỷ lệ chunk model cite không có thật |

### 5.3 Single-Prompt Judge
`src/eval/single_prompt_judge.py` — 1 LLM call (GPT-4o-mini) → 8 metrics. Vietnamese legal domain prompts.

### 5.4 Run Evaluation
```bash
# Qua API (admin)
uv run python src/eval/ragas_experiment.py

# Qua script
uv run python scripts/eval/run_agent_eval.py
```

### 5.5 Quickwins Applied
1. **Skip reranker** cho chitchat/OOS intents
2. **Dynamic `qdrant_top_k`**: 30 cho legal queries, thấp hơn cho non-legal
3. **15 FAQ shortcuts** seeded trong Qdrant
4. **Strip filler words** khi rewrite query ("vui lòng cho biết" → stripped)
5. **Dynamic graph weight**: entity → graph=0.7, standard → vector=0.8
6. **Cohere reranker retry+backoff**: 3 retries, exponential backoff, 429 handling

## 6. Cơ chế Fallback

Graceful degradation tại mọi layer:

| Layer | Khi lỗi | Fallback |
|---|---|---|
| GraphRAG core | Neo4j down | Legacy vector engine |
| Legacy engine | Engine error | Empty result with `search_type="error"` |
| Reranker | 429 / API error | Raw fusion scores |
| Dedup | Exception | Original results |
| Neo4j query | Timeout | Empty graph results |
| Cache | Redis down | Skip cache, continue |
| Langfuse | API error | Silent skip |
| Embedding | API error | Propagate error |

## 7. Trạng thái hiện tại

### Đã hoàn thành:
- ✅ Triple-Gated flow: Semantic Router → Agent → GraphRAG → Reflection → Output
- ✅ PipelineConfigBuilder với 6 decision functions động
- ✅ 5 reranker backends (Cohere, Jina, DashScope, OpenAI, VBPL)
- ✅ 4 embedder backends (OpenAI, Google, Cohere, HF)
- ✅ Cache L1 + L2 (Redis)
- ✅ Langfuse tracing toàn pipeline
- ✅ Single-Prompt Judge với 8 metrics (5 LLM + 3 chunk-based)
- ✅ 34 golden test cases với chunk citation ground truth
- ✅ 6 quickwins
- ✅ Input + Output guardrails (toxicity, injection, OOS, citation, hallucination)
- ✅ 30 guardrail tests, 7 integration points in chat_router.py

### Hạn chế còn lại:
- ⚠️ Neo4j relationship types (AMENDS, REVOKES, SUPERSEDES) chưa đầy đủ
- ⚠️ Cohere reranker 429 fallback không có flag trong response
- ⚠️ RRF score scale nhỏ (~0.0476 max) gây hiểu nhầm khi visualize
- ⚠️ Chunk ID mismatch giữa Qdrant và Neo4j ảnh hưởng dedup

### Next Steps:
- Tool call streaming trạng thái về frontend
- Multi-query expansion cho câu hỏi phức tạp
- Human calibration của LLM Judge (faithfulness=0.70 chưa validated)
- Unified citation tracking giữa Qdrant và Neo4j

---

*Cập nhật lần cuối: 16/05/2026*
