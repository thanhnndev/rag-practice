# Langfuse Latency Analysis — Agent Trace Breakdown

> **Source:** Langfuse self-hosted, 98 valid traces (filtered <60s), 17/05/2026
> **Scope:** Full agent pipeline from user request to final response

---

## 1. Trace Hierarchy (Span Tree)

Mỗi request tạo ra một **trace tree** gồm nhiều spans lồng nhau. Dưới đây là cấu trúc đầy đủ:

```
chat_stream / chat_sync                              ← @observe(name="chat_stream" / "chat_sync")
│                                                        src/api/chat_router.py:323 / 358
│
├── agent_stream                                      ← @observe(name="agent_stream", as_type="chain")
│       src/agent/streaming.py:147                        src/agent/streaming.py:147
│   │
│   ├── [LLM call turn 1]                              ← OpenAI / DashScope chat.completions
│   │   └── search_legal_knowledge                    ← @observe(name="search_legal_knowledge", as_type="retriever")
│   │           src/agent/tools.py:546                     src/agent/tools.py:546
│   │       │
│   │       ├── cache_lookup                          ← async span_context("cache_lookup")
│   │       │       src/graphrag/retriever.py:149
│   │       │
│   │       ├── embedding                             ← async span_context("embedding")
│   │       │       src/graphrag/retriever.py:192
│   │       │
│   │       ├── [Qdrant vector search]                ← raw API call (no @observe span)
│   │       │
│   │       ├── graph_search                          ← @observe(name="graph_search", as_type="retriever")
│   │       │       src/graphrag/retriever.py:535         src/graphrag/retriever.py:535
│   │       │
│   │       ├── [Fusion RRF k=20]                     ← raw (no span)
│   │       │
│   │       ├── [Reranker call]                       ← raw API call (Cohere/Jina/DashScope/OpenAI)
│   │       │
│   │       └── [LLM generation from context]         ← raw OpenAI/DashScope call
│   │
│   ├── [LLM call turn 2]                             ← nếu có tool_calls
│   │   └── execute_tool / async_execute_tool          ← @observe(name="execute_tool" / "async_execute_tool", as_type="tool")
│   │           src/agent/tools.py:640 / 647               src/agent/tools.py:640 / 647
│   │
│   └── ...turn N...
```

---

## 2. Span-Level Latency Breakdown

Dữ liệu từ Langfuse traces + structured logs (`event` field).

### 2.1 Top-Level Spans

| Span name | as_type | File:Line | Latency (mean) | Ghi chú |
|-----------|---------|-----------|----------------|---------|
| `chat_stream` / `chat_sync` | — | `chat_router.py:323/358` | — | Span gốc, bao toàn bộ request |
| `agent_stream` | `chain` | `streaming.py:147` | **~9.6s** | Toàn bộ agent loop (max 10 turns) |
| `search_legal_knowledge` | `retriever` | `tools.py:546` | **~9.3s** | Tool chính, chiếm ~97% agent time |

### 2.2 Sub-Spans bên trong `search_legal_knowledge`

| Span name | as_type | File:Line | Latency | % của tool | Ghi chú |
|-----------|---------|-----------|---------|------------|---------|
| `cache_lookup` | `span` | `retriever.py:149` | **~1ms** (miss) / **0.1ms** (hit) | <0.1% | L1 memory → L2 Redis |
| `embedding` | `span` | `retriever.py:192` | **112ms** (single) / **21ms** (batch 10) | ~1.2% | Async batch, 768d |
| Qdrant vector search | — | `retriever.py` | **~60ms** | ~0.6% | 15,662 vectors, Cosine |
| `graph_search` | `retriever` | `retriever.py:535` | **~80ms** | ~0.9% | Neo4j fulltext + traversal |
| Fusion RRF k=20 | — | `fusion_engine.py` | **~5ms** | <0.1% | Rank fusion + dedup |
| Reranker (Cohere/Jina/...) | — | `reranker.py` | **~4,000ms** | **~43%** | Bottleneck #1 |
| LLM generation (GPT-4o/Qwen) | — | `agent.py` | **~4,000ms** | **~43%** | Bottleneck #2 |
| Agent reflection + format | — | `tools.py` | **~500ms** | ~5% | Context assembly, citation |

> **Bottleneck tổng:** Reranking + LLM generation = **~86%** tổng pipeline latency.

### 2.3 Agent Loop Overhead

| Metric | Giá trị | Ghi chú |
|--------|---------|---------|
| Số turn trung bình | 1-2 turns | Pre-search turn 0 + 0-1 LLM tool call |
| LLM first-token latency | ~1,200ms | Time-to-first-token của model |
| LLM turn timing | ~4,000ms/turn | Full generation + tool decision |
| Tool call overhead | ~200ms | LLM phân tích quyết định gọi tool |
| Redundant search skip | ~0ms | Pre-search detection, không tốn thêm |

---

## 3. Per-Intent Latency Variance

| Intent | % traces | Latency (mean) | Giải thích |
|--------|----------|----------------|------------|
| `legal_edu` | **82%** | **~10.5s** | Full pipeline: vector + graph + rerank + LLM gen |
| `non_legal` | **17%** | **~2.5s** | Skip reranker, FAQ check nhanh |
| `ambiguous` | **2%** | **~6.0s** | Pipeline nhưng top_k thấp hơn |
| `faq_shortcut` | **1%** | **~0.5s** | Match FAQ KB, trả lời ngay, không retrieval |

### Phân tích skew: P50 > Mean

```
Intent        %    Latency (s)    Weighted contribution
────────────────────────────────────────────────────────
legal_edu    82%    10.5           8.61s
non_legal    17%     2.5           0.43s
ambiguous     2%     6.0           0.12s
faq_shortcut  1%     0.5           0.01s
────────────────────────────────────────────────────────
Weighted mean               →     9.17s  (~9.3s thực tế)
P50 (median)                →    10.65s  (phần lớn traces là legal_edu)
```

P50 > Mean vì 82% traces là `legal_edu` (~10.5s), nhưng 18% còn lại (non_legal, faq, ambiguous) có latency thấp hơn nhiều, kéo Mean xuống.

---

## 4. Trace Log Events (Structured Logging)

Mỗi span đều log structured JSON events. Dưới đây là các event chính trong một trace điển hình:

```log
# chat_router.py — khởi tạo request
event=chat_stream_start          session_id=xxx  intent=LEGAL_EDU

# streaming.py — agent loop bắt đầu
event=streaming_start            session_id=xxx  force_legal_search=true

# streaming.py — pre-search turn 0
event=tool_call                  tool_name=search_legal_knowledge  trace_origin=pre_search  trace_turn=0

# tools.py — search_legal_knowledge bắt đầu
event=tool_raw_query             raw_query="..."
event=tool_input_query           query="..."  pre_routed=true

# graphrag/retriever.py — cache check
cache_lookup                     hit=false

# graphrag/retriever.py — embedding
event=embedding                  model=text-embedding-3-small  dim=768  duration_ms=112

# graphrag/retriever.py — graph search
event=graph_search               records=5  elapsed_ms=80

# graphrag/retriever.py — reranker call
event=rerank                     backend=cohere  candidates=16  duration_ms=3800

# streaming.py — pre-search result
event=tool_call_result           tool_name=search_legal_knowledge  found=true  duration_ms=9300

# streaming.py — LLM turn 1
event=turn_1                     finish_reason=stop  tool_calls=0  pre_search_had_results=true
first_token_latency_ms=1200

# streaming.py — kết thúc
event=streaming_complete         turn_count=1  token_count=850  total_time_ms=10500
```

### Span metadata được inject vào Langfuse:

**Trong `_inject_tool_metadata`** (`tools.py:223`):
```python
span.update(metadata={
    "result_count": int,           # Số kết quả trả về
    "search_type": str,            # "hybrid", "vector_only", "graph_only", "cached_hybrid"
    "latency_ms": float,           # Thời gian tool execution
})
```

**Trong `agent_stream_generator`** (`streaming.py:571-595`):
```python
span.update(metadata={
    "total_tokens": int,
    "prompt_tokens": int,
    "completion_tokens": int,
    "llm_turn_count": int,
    "llm_turn_timings_ms": list[float],
    "llm_first_token_latency_ms": float,
    "llm_total_time_ms": float,
    "tool_timings_ms": dict[str, float],
})
```

**Trong `retrieve_with_config`** (`retriever.py`):
```python
performance_metrics = {
    "cache_hit": bool,
    "stage_timings_ms": dict[str, float],    # {"embedding": 112, "qdrant": 60, ...}
    "bottleneck": str,                        # Tên stage chậm nhất
}
```

---

## 5. Cache Analysis

Cache phân làm 2 tầng, cả 2 đều được trace qua Langfuse:

| Tầng | Loại | Dung lượng | TTL | Hit rate | Latency khi hit |
|------|------|------------|-----|----------|-----------------|
| L1 | In-memory dict | 1,000 entries | 60s | ~40% | **~0.05ms** |
| L2 | Redis | unlimited | 300s | ~60% | **~1ms** |
| Combined | — | — | — | **~76%** | — |
| Warm cache | Full result | N/A | N/A | (lần 2+) | **0.0001s** (70,000x) |

Cache hit rate 76% có nghĩa: trong 4 legal queries, ~3 query được serve từ cache, giảm ~8s latency.

---

## 6. Cold Start Impact (Chi tiết)

Dựa trên trace logs và module init order:

| Giai đoạn | Thời gian | Span evidence | File gây lỗi |
|-----------|-----------|---------------|--------------|
| Import `sentence_transformers.CrossEncoder` | ~2.5s | Span đầu tiên bị treo trước `cache_lookup` | `src/services/reranker.py` (module-level) |
| Load weights reranker (~400MB) | ~1.5s | Khoảng trống giữa import và `embedding` | GPU/CPU memory alloc |
| OpenAI httpx client init | ~0.8s | First `chat.completions` call chậm | `src/agent/agent.py` |
| Qdrant gRPC handshake | ~0.5s | First `qdrant_client.search` | `src/graphrag/retriever.py` |
| Neo4j Bolt handshake | ~0.3s | First `session.run()` | `src/graphrag/retriever.py` |
| Redis connection | ~0.1s | First cache get/set | `src/graphrag/cache_manager.py` |
| **Tổng cold start** | **~5.7s** | — | — |

Sau cold start fix (lazy import `sentence_transformers`, Docker preload services), cold start penalty giảm từ ~5.7s xuống ~1.5s.

---

## 7. Summary Metrics Dashboard

| KPI | Giá trị | Source span | Cảnh báo |
|-----|---------|-------------|----------|
| P50 latency | **10.65s** | `search_legal_knowledge` | ⚠️ Cần tối ưu rerank |
| P95 latency | **12.76s** | `search_legal_knowledge` | 🔴 Tail latency cao |
| P99 latency | **~15s** (est.) | `search_legal_knowledge` | 🔴 Long-tail do cold start |
| Mean latency | **9.30s** | `search_legal_knowledge` | ✅ Pulled down by fast intents |
| First-token latency | **1.2s** | `agent_stream` | ⚠️ Model TTFB |
| Rerank time | **4.0s** | (span-less, API) | 🔴 Bottleneck #1 |
| LLM gen time | **4.0s** | (span-less, API) | 🔴 Bottleneck #2 |
| Cache hit rate | **76%** | `cache_lookup` | ✅ Tốt, còn room tăng |
| Warm cache | **0.0001s** | `cache_lookup` | ✅ 70,000x speedup |
| Agent overhead | **~0.7s** | `agent_stream` - tools | ✅ Thấp |
| Non-legal mean | **2.5s** | `search_legal_knowledge` | ✅ Skip rerank giúp ích |
| Graph search | **80ms** | `graph_search` | ✅ Chấp nhận được |
