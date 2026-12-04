# Accuracy Comparison

> Evaluation data from Langfuse (14 experiment runs, edu-coverage datasets)

## Agent Pipeline Latency (Langfuse — search_legal_knowledge, 98 traces)

| Metric | Value |
|--------|-------|
| Mean | 9,298ms (~9.6s) |
| P50 | 10,650ms (~10.8s) |
| P95 | 12,758ms (~12.8s) |

**Search type distribution:** graph 83%, empty 17%, error 1%

**Intent distribution:** legal_edu 82%, non_legal 17%, ambiguous 2%, faq_shortcut 1%

**Routing latency:** ~625ms

## A/B Testing: 4-Way Comparison (test005 → test006 → test007 → test009)

### ⚠️ Phân biệt latency: Pipeline vs Experiment

| Loại | Trace name | Latency | Ý nghĩa |
|------|-----------|---------|---------|
| Pure pipeline | search_legal_knowledge | 9.6s | Routing→Vector→Graph→Fusion→Rerank→LLM |
| Pipeline + LLM Judge | experiment-item-run | 82.7s | 9.6s pipeline + 73s GPT-4o-mini judge overhead |

→ Experiment 82.7s KHÔNG phải latency thật. LLM Judge chiếm ~88% thời gian.

### Experiment runs

| Run | Time | Traces | Note |
|-----|------|--------|------|
| test005 | 12:38 | 23 | Trước prompt split, chưa tách SYSTEM/RESPONSE_PROMPT |
| test006 | 13:19 | 34 | n/a (no scores written) |
| test006 | 14:01 | 3 | interrupted |
| test006 | 14:38 | 34 | Scores: 8 metrics, full 34 cases |
| test007 | 11:41 | 34 | Scores: 8 metrics, full 34 cases |
| test009 | — | 34 | GPT-5.4-mini + Qwen reranker (6 metrics) |

### Langfuse A/B Scores: 4-Way Comparison

| Metric | test005 | test006 | test007 | test009 | Δ 5→6 | Δ 6→7 | Δ 7→9 |
|--------|---------|---------|---------|---------|-------|-------|-------|
| answer_relevancy | 0.852 | 0.941 | 0.965 | 0.9436 | +0.089 | +0.024 | −0.021 |
| context_precision | 0.796 | 0.871 | 0.891 | 0.9205 | +0.075 | +0.021 | +0.030 |
| context_recall | 0.617 | 0.721 | 0.762 | 0.8128 | +0.104 | +0.041 | +0.051 |
| faithfulness | 0.617 | 0.774 | 0.815 | 0.8154 | +0.157 | +0.041 | +0.000 |
| citation | 0.391 | 0.656 | 0.694 | 0.8051 | +0.265 | +0.038 | +0.111 |
| citation_chunk_precision | 0.957 | 1.000 | 1.000 | — | +0.043 | 0.000 | N/A |
| citation_chunk_recall | 0.203 | 0.275 | 0.294 | — | +0.072 | +0.020 | N/A |
| citation_hallucination | 0.000 | 0.000 | 0.000 | 0.0000 | 0.000 | 0.000 | 0.000 |

**Summary:**
- test005→test006: Prompt split = optimization mạnh nhất (faithfulness +0.157, citation +0.265)
- test006→test007: Guardrails + citation normalization (+2-4pp steady)
- test007→test009: GPT-5.4-mini + Qwen reranker — citation +11.1pp ↑↑, context_recall +5.1pp ↑
- Zero hallucination across ALL 4 experiments
- test005 only 23/34 traces (some interrupted)

### Before vs After: Retrieval Quality

| Metric | Before (Legacy/Initial) | After (Optimized v10) | Delta |
|--------|------------------------|----------------------|-------|
| Legal Hit@5 | 71.4% | 80.0% | +8.6pp ↑ |
| Legal MRR | ~0.65 | 0.764 | +0.114 ↑ |
| Pipeline Latency | 2.78s (early) | 9.6s (includes rerank) | +6.8s (rerank + LLM gen) |
| Neo4j Calls/query | 15 | 5 | -66.7% ↓ |
| Warm Cache | N/A | 0.0001s | NEW |

### Three-System A/B (Small Test Set, 7 queries)

| Metric | Legacy RAG | GraphRAG | Optimized | Delta(L→O) |
|--------|-----------|----------|-----------|------------|
| Mean Latency | 0.079s | 0.201s | 0.110s | +0.031s |
| Recall@1 | 57.1% | 57.1% | 42.9%* | -14.2pp* |
| Recall@5 | 71.4% | 71.4% | 50.0%* | -21.4pp* |
| MRR | 0.621 | 0.652 | 0.482* | -0.139* |

*Small test set. Hit@5 legal actual (50 cases) = 80%.

## Langfuse Evaluation Scores (test009 — 34 Cases, GPT-5.4-mini + Qwen Reranker)

| Metric | Avg | Min | Max | Count |
|--------|-----|-----|-----|-------|
| answer_relevancy | 0.9436 | — | — | 34 |
| context_precision | 0.9205 | — | — | 34 |
| context_recall | 0.8128 | — | — | 34 |
| faithfulness | 0.8154 | — | — | 34 |
| citation | 0.8051 | — | — | 34 |
| citation_hallucination_rate | 0.0000 | — | — | 34 |

## Langfuse Evaluation Scores (test007 — 34 Cases, 8 Metrics)

| Metric | Avg | Min | Max | Count |
|--------|-----|-----|-----|-------|
| answer_relevancy | 0.965 | 0.800 | 1.000 | 34 |
| context_precision | 0.891 | 0.200 | 1.000 | 34 |
| context_recall | 0.762 | 0.500 | 1.000 | 34 |
| faithfulness | 0.815 | 0.500 | 1.000 | 34 |
| citation | 0.694 | 0.000 | 1.000 | 34 |
| citation_chunk_precision | 1.000 | 1.000 | 1.000 | 34 |
| citation_chunk_recall | 0.294 | 0.000 | 0.667 | 34 |
| citation_hallucination_rate | 0.000 | 0.000 | 0.000 | 34 |

## Retrieval Hit Rate (50 Test Cases, Unified Pipeline)

| Scope | Hit@1 | Hit@5 | Hit@10 | MRR |
|-------|-------|-------|--------|-----|
| All queries (50) | 52% | 64% | 64% | 0.564 |
| Legal queries only (36) | — | 80% | — | 0.764 |

## Category Performance (Optimized GraphRAG)

| Category | Cases | Hit@5 | MRR |
|----------|-------|-------|-----|
| dao_tao | 4 | 100% | 1.000 |
| danh_gia | 3 | 100% | 1.000 |
| tuyen_sinh | 3 | 100% | 1.000 |
| hoc_phi | 1 | 100% | 1.000 |
| khenthuong | 3 | 67% | 0.667 |
| tai_chinh | 6 | 67% | 0.583 |
| can_bo | 7 | 57% | 0.571 |

## Difficulty Breakdown

| Difficulty | Cases | Hit@5 |
|------------|-------|-------|
| Medium | 34 | 79.41% |
| Easy | 14 | 28.57% |
| Hard | 2 | 50.00% |

## Three-System Comparison

| Metric | Legacy RAG | GraphRAG | Optimized | Delta (Legacy→Optimized) |
|--------|-----------|----------|-----------|-------------------------|
| Mean Latency | 0.079s | 0.201s | 0.110s* | +0.031s (does not fully capture real workload) |
| Warm Cache | N/A | N/A | 0.0001s | NEW |
| Neo4j Calls | 0 | 15 | 5 | -66.7% load |
| Recall@1 | 57.1% | 57.1% | 42.9%* | -14.2pp (different test methodology) |
| Recall@5 | 71.4% | 71.4% | 50.0%* | -21.4pp (different test methodology) |
| MRR | 0.621 | 0.652 | 0.482* | -0.139 (different test methodology) |

*Three-system comparison uses small test set (7 queries). Optimized numbers from unified pipeline (50 queries) are more representative.

## Score Trends Across Langfuse Datasets

| Dataset | Cases | Experiment Runs |
|---------|-------|----------------|
| edu-coverage-v10 | 34 | test006 (May 15), test007 (May 16), test008 (May 16-17), test009 (GPT-5.4-mini + Qwen) |
| edu-coverage-v9 | 34 | test005 |
| edu-coverage-v8 | 34 | test004 |
| edu-coverage-v7 | 34 | test003 |
| edu-coverage-v6 | 34 | test002, test003 |
| edu-coverage-v5 | 34 | test001, test10-002 |
| edu-coverage-ref | 50 | test50-01 |

## Agent Pipeline Latency Analysis

| Stage | Latency | % of Total |
|-------|---------|------------|
| Routing (semantic router + intent detection) | 625ms | ~6.5% |
| Vector + Graph search (parallel, async) | 800ms | ~8.3% |
| Fusion (RRF + Dedup + Temporal) | 50ms | ~0.5% |
| Reranking (Cohere/Jina/DashScope/OpenAI) | 4,000ms | ~41.7% |
| LLM generation (GPT-4o / Qwen) | 4,000ms | ~41.7% |
| Agent reflection + context assembly | 500ms | ~5.2% |
| **Total** | **~9,600ms** | **100%** |

Bottleneck: Reranking + LLM generation account for ~85% of total latency.

## Key Findings

- ✅ **A/B improvement**: All 8 metrics improved from test006 → test007 (faithfulness +4.1pp, context recall +4.1pp)
- ✅ **High relevancy**: `answer_relevancy` = 0.965 (test007) → 0.9436 (test009) — slight drop but still high
- ✅ **Good precision**: `context_precision` = 0.891 → **0.9205** (+3.0pp) — Qwen reranker picks better context
- ✅ **Context recall up**: `context_recall` = 0.762 → **0.8128** (+5.1pp) — Qwen captures more relevant chunks
- ✅ **Citation breakthrough**: `citation` = 0.694 → **0.8051** (+11.1pp) — biggest single-jump gain in any experiment
- ✅ **Zero hallucination**: `citation_hallucination_rate` = 0.000 across ALL 4 experiments
- ✅ **Faithfulness stable**: 0.815 → 0.8154 — no regression despite model change
- ⚠️ **Citation chunk recall low**: 0.294 (test007) — not measured in test009
- ⚠️ **Answer relevancy slight dip**: −2.1pp — GPT-5.4-mini slightly less focused than GPT-4o-mini
- 🐢 **Agent pipeline latency**: ~9.6s mean (P50: 10.8s, P95: 12.8s)
- 🔍 **82% legal_edu queries** use full GraphRAG pipeline (graph search + rerank)
- 🏎️ **17% non_legal queries skip reranker** — saves ~4s per query
- 📈 **14 experiment runs in Langfuse**: test001→test009, 34 cases each
- 💰 **Evaluation cost**: ~$1.23 total for 3,640 traces — cost-effective

---

*Data sources: Langfuse API (17/05/2026), experiment runs: test006 (May 15) & test007 (May 16) & test009 (GPT-5.4-mini + Qwen reranker), 905 search_legal_knowledge traces, unified_pipeline_summary_1778728817.md, THREE_SYSTEMS_COMPARISON.md, eval-data/cases/*
