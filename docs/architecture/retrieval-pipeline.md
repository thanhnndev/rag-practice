# Retrieval Pipeline Detail (3-Stage Gated + GraphRAG)

## 1. Overview

Hệ thống sử dụng cơ chế truy hồi đa tầng với Triple-Gated Cascading Flow: **Semantic Routing → PipelineConfigBuilder → GraphRAG Hybrid Search → Fusion → Reranking → Agent Reflection**.

Mỗi query được phân tích động để chọn retrieval path tối ưu.

## 2. The 3-Gate Architecture

### Gate 1: RouteHandler & SemanticRouter
- **RouteHandler.handle()** — 4 tầng routing:
  1. Specific legal pattern match → LEGAL (direct)
  2. Out-of-scope keyword → soft-OOS
   3. FAQ lookup (score > 0.85 trong Qdrant `faq_kb_openai`) → FAQ shortcut
  4. SemanticRouter route → LEGAL/AMBIGUOUS/OOS
- **SemanticRouter** — 6 intent classes: `LEGAL_EDU`, `AMBIGUOUS`, `NON_LEGAL`, `CLARIFY`, `CHITCHAT`, `OUT_OF_SCOPE`
  - Rule-based: ~30‑40 regex patterns (`detect_intent_rule_based()`)
  - Centroid semantic: cosine similarity với reference examples
  - Ambiguity detection: `detect_ambiguity()` — word count, vague terms, entity presence

### Gate 2: PipelineConfigBuilder & GraphRAG
- **PipelineConfigBuilder.build_config()** — sinh `GraphRAGConfig` động từ query features:
  - `_should_use_graph()` — confidence < 0.6 hoặc AMBIGUOUS → bật graph
  - `_dynamic_top_k()` — legal queries: 30, ambiguous: 20, others: 10
  - `_dynamic_weights()` — entity query: graph=0.7/vector=0.3, standard: vector=0.8/graph=0.2
  - `_should_rerank()` — skip reranker cho CHITCHAT/OUT_OF_SCOPE
  - Strip filler words khi normalize query ("vui lòng cho biết" → stripped)

- **GraphRAGRetriever.retrieve_with_config()**:
  - Vector search: Qdrant hybrid (vector + BM25 via MatchText, K=60)
  - Graph search: Neo4j fulltext + relationship traversal (async)
  - Parallel execution via `asyncio.gather`

### Gate 3: Fusion → Reranking → Reflection
- **FusionEngine**:
  - RRF fusion: `1/(rank + 20)`, weighted scores theo config
  - Dedup: TF-IDF + cosine similarity (threshold 0.8)
  - Temporal fusion: date-based decay nếu có `target_date`
  - MMR diversity: max 3 snippets per document (configurable `mmr_per_doc_limit`)

- **Metadata Filtering**:
  - `QueryFilterExtractor` trích xuất: doc_type, scope (tỉnh/thành phố), status (Còn/Hết hiệu lực), year, doc_id từ query
  - `QdrantFilterBuilder` tạo filter: must=status/doc_type/year/doc_id, should=scope (boost, không lọc cứng)
  - Scope normalization: tự động sinh variant formats — "Tỉnh Bà Rịa-Vũng Tàu", "Thành Phố Hà Nội", "Tỉnh Hưng Yên" — dùng MatchAny
  - Scope ở should → văn bản quốc gia (Toàn quốc) vẫn xuất hiện, văn bản tỉnh được ưu tiên điểm cao hơn

- **Reranker (5 backends, chọn theo `RERANKER_TYPE`)**:
  - `COHERE`: `rerank-multilingual-v3.0` — 3 retries, exponential backoff khi 429
  - `JINA`: `jina-reranker-v2-base-multilingual`
  - `DASHSCOPE`: `qwen3-rerank`
  - `OPENAI`: `gpt-4o-mini` (LLM-as-reranker)
  - `VBPL`: local CrossEncoder (GPU) — lazy import, không load PyTork khi dùng API reranker

- **Agent Reflection**: Tự kiểm tra kết quả, retry với keywords khác nếu rỗng

## 3. Performance Optimizations (Quickwins)

| Optimization | Detail |
|---|---|
| Skip reranker | Cho chitchat/OOS intents (tiết kiệm latency + chi phí API) |
| Dynamic top_k | 30 legal, 20 ambiguous, 10 non-legal |
| Dynamic weights | entity→graph=0.7, standard→vector=0.8 |
| FAQ shortcuts | 15 FAQs seeded, score threshold 0.85 |
| Filler word stripping | "vui lòng cho biết" → stripped trong `normalize_query()` |
| Cohere retry+backoff | 3 retries, base_delay=1s, exponential |

## 4. Performance Metrics

- **Recall@1**: ~84% (legal queries)
- **Recall@10**: ~84%
- **Latency**: ~1.8s (without reranker)
- **Citation coverage**: 100% (required by system prompt)
- **Cohere reranker**: ~2–5s additional (when available)

---

*Cập nhật lần cuối: 14/05/2026*
