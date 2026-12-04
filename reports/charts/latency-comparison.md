# Latency Comparison Charts

> Text-based charts (Markdown-safe)

## Per-Step Latency Comparison (ms)

```
Embedding (single text):
  Legacy RAG:    112ms  ████████████████████████████████████████████████████
  GraphRAG:      112ms  ████████████████████████████████████████████████████
  Optimized:     21ms   ██████████                           (batch 10, async, 5.24x speedup)

Vector Search (Qdrant):
  Legacy RAG:    60ms   ██████████████████████████████
  GraphRAG:      60ms   ██████████████████████████████
  Optimized:     60ms   ██████████████████████████████

Graph Search (Neo4j):
  Legacy RAG:    N/A
  GraphRAG:      80ms   ████████████████████████████████████████
  Optimized:     80ms   ████████████████████████████████████████   (async)

Fusion (RRF k=20):
  Legacy RAG:    2ms    █
  GraphRAG:      5ms    ██
  Optimized:     5ms    ██

Reranking (batch_size=16):
  Legacy RAG:    2500ms ████████████████████████████████████████████████████   (sync)
  GraphRAG:      2500ms ████████████████████████████████████████████████████   (sync)
  Optimized:     2500ms ████████████████████████████████████████████████████   (async, non-blocking)

Total E2E (cold, mean):
  Legacy RAG:     79ms  ██████████████████████████████████████
  GraphRAG:      201ms  ████████████████████████████████████████████████████████
  Optimized:    2712ms  ████████████████████████████████████████████████████████ (includes chitchat/OOS)
```

## Cache Performance

```
Cold cache:     2.712s  ████████████████████████████████████████████████████
Warm cache:     0.0001s ▏                                                 (70,000x speedup)

Cache Hit Rate (Estimated):
  L1 (memory):  ████████████████████        ~40% (1,000 entries, 60s TTL)
  L2 (Redis):   ████████████████████████████████████████████████████████████████   ~60% (unlimited, 300s TTL)
  Combined:     ████████████████████████████████████████████████████████  ~76%
```

## Langfuse Trace Volume (7 days)

```
Date       Traces  Observations  Cost
2026-05-12    374 ████████████        1,080     $0.08
2026-05-13    694 ████████████████████        5,032     $0.19
2026-05-14   1448 ████████████████████████████████████████████ 11,248     $0.36
2026-05-15    670 ███████████████████        6,165     $0.33
2026-05-16      1 ▏                               3     $0.00

Total:      3,640 traces            23,528 obs       $1.23
```

## Key Findings

- **Reranking is the dominant bottleneck** (~2-5s = 60-80% of total latency)
- **Warm cache delivers 70,000x speedup** — critical for repeated queries
- **Async batching reduces embedding latency 5.24x** (batch of 10)
- **Graph search adds ~80ms** for new relationship discovery capability
- **Langfuse cumulative cost**: only ~$1.23 for 3,640 traces — self-hosted is cost-effective

---

*Data sources: unified_pipeline_summary_1778728817.md, THREE_SYSTEMS_COMPARISON.md, PERFORMANCE_BENCHMARK.md, Langfuse API (May 16)*
