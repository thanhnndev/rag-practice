# Evaluation Data Catalog

> Compiled: 16/05/2026

## 1. Benchmark Results

### 1.1 Unified Pipeline Summary
- **File:** `eval-data/results/unified_pipeline_summary_1778728817.md`
- **Date:** 2026-05-14
- **Test Cases:** 50 (50 successful, 0 failed)
- **Key Metrics:**
  - Hit@1: 52.00%, Hit@5: 64.00%, Hit@10: 64.00%
  - MRR: 0.564, Recall: 45.00%
  - Mean Latency: 2.712s, P95: 4.537s, P99: 7.270s
  - Graph Usage Rate: 82.00%, Rerank Usage Rate: 100.00%
- **Pipeline Version:** Optimized GraphRAG (triple-gated)

### 1.2 Unified Pipeline Report (JSON)
- **File:** `eval-data/results/unified_pipeline_report_1778728817.json`
- **Date:** 2026-05-14
- **Content:** Full per-query JSON results with scores, intent classification, latency breakdown
- **Format:** JSON structured with `experiment_id`, `total_cases`, `results[]`

### 1.3 Quick Performance Report
- **File:** `eval-data/results/QUICK_PERFORMANCE_REPORT.md`
- **Date:** Unknown (pre-2026-05-14)
- **Content:** High-level system config and expected performance estimates
- **Key Estimates:**
  - Simple queries: < 200ms, Complex graph: < 500ms, Temporal: < 600ms
  - Expected Hit@5: >85%, MRR: >0.75
- **Note:** Estimated values, not actual measurements

### 1.4 GraphRAG Integration Summary
- **File:** `eval-data/results/GRAPH_RAG_INTEGRATION_SUMMARY.md`
- **Date:** Unknown
- **Content:** Documents initial GraphRAG integration architecture, components, API endpoints
- **Key Details:**
  - Neo4j + Redis integration via Docker Compose
  - 6 core GraphRAG modules in `src/graphrag/`
  - 7 GraphRAG API endpoints

### 1.5 GraphRAG Performance Summary
- **File:** `eval-data/results/GRAPHRAG_PERFORMANCE_SUMMARY.md`
- **Date:** Unknown
- **Content:** Performance optimization strategy for GraphRAG transition
- **Key Details:**
  - 661 legal documents, 15k chunks, 768d embeddings
  - Hybrid vector-graph architecture with fusion layer
  - Parallel async processing, connection pooling

### 1.6 Performance Benchmark Report
- **File:** `eval-data/results/PERFORMANCE_BENCHMARK.md`
- **Date:** Unknown
- **Content:** Baseline performance metrics before GraphRAG optimizations
- **Key Metrics:**
  - Single embedding: 0.112s, Batch (10): 0.214s (5.24x speedup)
  - 15,662 vectors in Qdrant, 768d, Cosine distance
  - CUDA OOM during reranking (identified bottleneck)

### 1.7 Three Systems Comparison
- **File:** `eval-data/results/THREE_SYSTEMS_COMPARISON.md`
- **Date:** 2026-05-06
- **Content:** Legacy RAG vs Standard GraphRAG vs Optimized GraphRAG
- **Key Metrics:**
  - Mean Latency: Legacy 0.079s → Standard 0.201s → Optimized 0.110s
  - Warm Cache: 0.0001s (70,000x speedup)
  - Neo4j Read Load: 0 → 15 → 5 calls (66.7% reduction)
  - Recall@1: Legacy 57.1%, Standard 57.1%, Optimized 42.9%
- **Note:** Based on small representative test set

## 2. Test Case Coverage

### 2.1 Education Law Coverage (50 cases)
- **File:** `eval-data/cases/education_graphrag_coverage_50.json`
- **Date:** 2026-05-14/15
- **Cases:** 50 total (34 filtered, excluded 16 with score < 0.035)
- **Format:** JSON with `relative_chunks`, `expected_citations`, `expected_chunk_titles`

### 2.2 Agent Test Cases
- **File:** `eval-data/cases/agent_cases.json`
- **Date:** 2026-05-05
- **Content:** Agent evaluation test cases

### 2.3 RAGAS Benchmark (20 cases)
- **File:** `eval-data/cases/ragas_benchmark_20.json`
- **Date:** 2026-05-14
- **Content:** RAGAS evaluation dataset (20 cases)

### 2.4 Retrieval Benchmark (20 cases)
- **File:** `eval-data/cases/retrieval_benchmark_actual_20.json`
- **Date:** 2026-05-14
- **Content:** Actual retrieval benchmark results (20 cases)

### 2.5 Retrieval Benchmark Small
- **File:** `eval-data/cases/retrieval_benchmark_small.json`
- **Date:** 2026-05-12
- **Content:** Smaller retrieval benchmark dataset

### 2.6 Retrieval Validation Generations
- **File:** `eval-data/cases/retrieval_validation_gen.json`, `retrieval_validation_gen_2.json`
- **Date:** 2026-05-04
- **Content:** Generated validation cases for retrieval testing

### 2.7 Verification Report
- **File:** `eval-data/cases/verification_report.json`
- **Date:** 2026-05-14
- **Content:** Comprehensive verification report with scores and evaluations

## 3. Test Suite Coverage

### 3.1 Integration & Unit Tests
| File | Tests | Coverage |
|------|-------|----------|
| `tests/test_integration.py` | Integration tests | Full pipeline, cascading flow |
| `tests/test_chat.py` | Chat tests | Sync/streaming chat, agent |
| `tests/test_auth.py` | Auth tests | Register, login, verify, API keys |
| `tests/test_sessions.py` | Session tests | CRUD, messages, feedback |
| `tests/test_admin_api.py` | Admin tests | Users, keys, metrics, logs |
| `tests/test_cascading_flow.py` | Flow tests | Triple-gated routing end-to-end |
| `tests/test_comprehensive_verification.py` | Comprehensive | Cross-component verification |

Total test files: 37

## 4. Performance Metrics (from benchmark_suite.py)

### 4.1 Per-Step Latency
- Embedding: ~0.112s (single), ~0.021s avg (batch 10)
- Vector search: Qdrant with 15,662 vectors
- Graph traversal: Neo4j fulltext + relationship traversal
- Fusion: RRF k=20
- Rerank: ~2-5s additional (Cohere API)
- Total (end-to-end): Mean 2.712s, Median 2.830s, P95 4.537s

### 4.2 Cache Performance
- L1: In-memory dict, 1,000 entries, 60s TTL
- L2: Redis, unlimited, 300s TTL
- Cache key v2: MD5 of normalized query
- Fuzzy cache: embedding cosine > 0.95
- Warm cache latency: 0.0001s (70,000x speedup over cold)

## 5. Architecture Decision Evidence

### 5.1 GraphRAG Migration
- **Decision:** Upgrade from traditional RAG to GraphRAG
- **Evidence:** THREE_SYSTEMS_COMPARISON.md (2026-05-06)
- **Result:** Added graph traversal for relationship discovery; latency trade-off acceptable

### 5.2 Async Pipeline
- **Decision:** Convert sync to async for embedding/reranking
- **Evidence:** QUICK_PERFORMANCE_REPORT.md, benchmark_suite.py
- **Result:** Per-step timing, parallel vector+graph execution

### 5.3 Cache Key v2
- **Decision:** Normalized query hashing for better hit rates
- **Evidence:** cache_manager.py implementation
- **Result:** Warm cache achieves 70,000x speedup

### 5.4 Cross-Document Dedup
- **Decision:** Cross-document safe deduplication (never dedup chunks from different docs)
- **Evidence:** fusion_engine.py:309
- **Result:** Same-document chunks deduped at 0.8 TF-IDF threshold; cross-document preserved

## 6. Data Sources Index

| Source | Type | Location |
|--------|------|----------|
| Result reports | Markdown | `eval-data/results/*.md` (6 files) |
| Result data | JSON | `eval-data/results/*.json` (1 file) |
| Test cases | JSON | `eval-data/cases/*.json` (8 files) |
| Test suite | Python | `tests/*.py` (37 files) |
| Benchmark runner | Python | `src/graphrag/benchmark_suite.py` (368 lines) |
| Performance monitor | Python | `src/graphrag/performance_monitor.py` (769 lines) |
| Planning artifacts | Markdown | `.planning/*.md` (various) |
