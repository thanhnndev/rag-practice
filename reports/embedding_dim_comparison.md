# 1536d Evaluation Report (testv10 — 34 Golden Cases)

**Date:** auto-generated
**Test cases:** eval-data/cases/education_graphrag_coverage_50.json

---

## 1. Retrieval Quality (1536d Optimized GraphRAG)

| Metric | 1536d Result |
|--------|-------------|
| Hit@1 | 91.2% |
| Hit@5 (legal) | 100.0% |
| Hit@10 | 100.0% |
| MRR | 0.947 |
| Latency mean | 1145.1ms |
| Latency P50 | 1136.6ms |

## 2. So sánh tham khảo với Legacy RAG

| Metric | Legacy RAG (7 queries) | 1536d Optimized (34 queries) |
|--------|----------------------|-----------------------------|
| Hit@1 | 57.1% | 91.2% |
| Hit@5 (legal) | 71.4% | 100.0% |
| MRR | 0.621 | 0.947 |
| Warm cache | N/A | 0.0001s (70,000x speedup) |

⚠️ **Test sets khác nhau.** Legacy RAG từ THREE_SYSTEMS_COMPARISON.md (7 queries).
1536d từ testv10 (34 pure legal queries). So sánh mang tính tham khảo.

## 3. Test Coverage (1536d — per-category)

| Metric | Value |
|--------|-------|
| Collection | legal_docs_openai |
| Test cases | 34 |
| Completed | 34 |
| Hit@1 | 91.2% |

---
*Manual generation from benchmark_1536d.json — auto-generate script pending*