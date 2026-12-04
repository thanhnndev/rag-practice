# GraphRAG Production Implementation Guide

Tài liệu này chi tiết các kỹ thuật tối ưu hóa được áp dụng để đưa GraphRAG vào môi trường Production.

## 1. Cơ chế Singleton (Resource Management)

Để tránh lãng phí tài nguyên RAM/VRAM và lỗi xung đột khi khởi tạo mô hình nhiều lần, hệ thống sử dụng các Manager lớp Singleton.

### EmbedderManager
- **Mục tiêu**: Đảm bảo chỉ có một thực thể mô hình Embedding được nạp.
- **Sử dụng**: `from src.services.embedder import get_embedder`.
- **Hoạt động**: Chọn embedder theo `EMBEDDING_MODEL` trong `.env` và giữ một instance dùng chung.
- **4 providers**:
  - `OPENAI` (mặc định): `text-embedding-3-small`, 1536 dimensions
  - `GOOGLE`: `gemini-embedding-001` (output_dimensionality configurable)
  - `COHERE`: `embed-multilingual-v3.0` (OpenAI-compatible endpoint)
  - `HF`: `mainguyen9/vietlegal-harrier-0.6b` (local, chọn CPU/GPU)
- Với provider API thì singleton chỉ là no-op; với HF mới nạp weights local.

### RerankerManager
- **Mục tiêu**: Quản lý bộ tái xếp hạng, quan trọng khi chạy trên GPU.
- **Sử dụng**: `from src.services.reranker import get_reranker`.
- **5 backends** (chọn theo `RERANKER_TYPE`):
  - `COHERE` (mặc định): `rerank-multilingual-v3.0` — REST API, retry 3 lần + exponential backoff khi 429
  - `JINA`: `jina-reranker-v2-base-multilingual` — REST API
  - `DASHSCOPE`: `qwen3-rerank` — REST API
  - `OPENAI`: `gpt-4o-mini` — LLM-as-reranker
  - `VBPL`: local CrossEncoder — GPU/CUDA (`_VBPLReranker`)
- **Cohere 429 handling**: Retry tối đa 3 lần với `base_delay=1.0s`, exponential backoff. Nếu hết retries, fallback về raw fusion scores.

## 2. PipelineConfigBuilder — Cấu hình Retrieval Động

Thay vì hardcode retrieval parameters, hệ thống dùng `PipelineConfigBuilder` (`src/graphrag/pipeline_builder.py`) để sinh `GraphRAGConfig` động:

```python
config = {
    "use_vector": True,
    "use_graph": True,          # confidence < 0.6 hoặc AMBIGUOUS
    "use_relationships": False, # intent-dependent
    "qdrant_top_k": 30,         # 10-30 tùy intent
    "use_rerank": True,         # skip cho chitchat/OOS
    "vector_weight": 0.8,       # dynamic theo intent
    "graph_weight": 0.2,
}
```

## 3. Truy vấn Bất đồng bộ (Async Neo4j)

Chuyển đổi từ luồng đồng bộ sang `AsyncDriver`:

```python
async_driver = get_async_neo4j_driver()
async with async_driver.session() as session:
    result = await session.run(cypher_query, parameters)
```

**Lợi ích**: API không bị treo khi Neo4j xử lý query đồ thị phức tạp.

## 4. Cơ chế Fallback (Circuit Breaker)

- **Trigger**: Khi `GraphRAGRetriever` phát hiện lỗi kết nối Neo4j hoặc lỗi Cypher.
- **Action**: Hệ thống tự động chuyển sang `self.legacy_engine.retrieve_async()`.
- **Kết quả**: Người dùng vẫn nhận được câu trả lời thay vì lỗi 500.

Graceful degradation tại mọi layer: reranker fallback → fusion scores, dedup fallback → raw results, cache fallback → skip cache.

## 5. Tích hợp Cache (L1 + L2)

| Tầng | Storage | TTL | Dung lượng |
|---|---|---|---|
| L1 | In-memory dict (L1) | 60 giây | 1,000 entries |
| L2 | Redis | 300 giây | Unlimited |

- **Cache key v2**: MD5 của query đã normalize, loại bỏ tham số chiến lược
- **Fuzzy match**: embedding cosine > 0.95 cho query tương tự ngữ nghĩa
- GraphRAG query results được cache sau fusion (trước reranker)

## 6. Triple-Gated Flow

```
Gate 1: RouteHandler → SemanticRouter → FAQ check → Intent classification
Gate 2: PipelineConfigBuilder → GraphRAG hybrid search (Qdrant + Neo4j)
Gate 3: Fusion → Reranking → Agent Reflection → Self-correction
```

Chi tiết tại `docs/architecture/overview.md`.

## 7. Hệ thống Đánh giá

### Evaluation Framework
- **34 golden test cases** (lọc từ 50)
- **Single-Prompt Judge**: 1 LLM call → 8 metrics
  - 5 LLM metrics: faithfulness, answer_relevancy, context_precision, context_recall, citation
  - 3 chunk-based: citation_chunk_precision, citation_chunk_recall, citation_hallucination_rate
- **Langfuse Integration**: Experiment scoring qua `run_experiment()`, dataset `edu-coverage-v8`
- **Citation accuracy**: Dùng chunk ID ground truth thay vì LLM-only

### Quickwins
1. Skip reranker cho chitchat/OOS
2. Dynamic qdrant_top_k (30 legal, 10-20 others)
3. 15 FAQ shortcuts seeded
4. Strip filler words trong rewrite
5. Dynamic graph weight (entity→0.7, standard→0.2)
6. Cohere retry+backoff (3 retries)

---

*Cập nhật lần cuối: 14/05/2026*
