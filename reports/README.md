# reports/ — Evaluation & Analysis Reports

## Directory Structure

```
reports/
├── README.md                           ← This file: index + audience guide
├── SUMMARY.md                          ← Executive summary for evaluators
├── evaluation-evidence-report.md       ← Master report (stakeholder-facing)
├── evaluation-data-gathered.md         ← Data inventory (developer-facing)
├── EVAL-REVIEW.md                      ← Retroactive audit of evaluation infrastructure
├── langfuse-latency-analysis.md        ← Full Langfuse trace breakdown, span tree, cold start analysis
├── embedding_dim_comparison.md         ← 1536d GraphRAG evaluation on testv10 (34 cases)
├── benchmark-data-compiled.json        ← Normalized benchmark data (JSON, source of truth)
├── benchmark_1536d.json                ← 1536d benchmark results (JSON)
├── charts/
│   ├── README.md                       ← Chart format guide
│   ├── latency-comparison.md           ← Latency + cache + Langfuse volume
│   └── accuracy-comparison.md          ← A/B testing (4-way), eval scores, pipeline analysis
└── screenshots/                        ← UI screenshots for documentation
```

## Audience Guide

| File | Target Audience | Purpose | Update Frequency |
|------|----------------|---------|-----------------|
| `evaluation-evidence-report.md` | **Stakeholders, PMs, engineers** | Full lifecycle report — architecture evolution, quantitative/qualitative analysis, recommendations | Per milestone |
| `evaluation-data-gathered.md` | **Developers, data scientists** | Raw data catalog — what eval data exists and where to find it | When new eval data added |
| `langfuse-latency-analysis.md` | **Engineers, evaluators** | Full Langfuse trace tree, span-level latency, cold start analysis, per-intent variance | When pipeline changes |
| `SUMMARY.md` | **Evaluators, judges** | Executive summary of key metrics — Hit@1, latency, cost, recommendations | Per milestone |
| `charts/latency-comparison.md` | **Presentations, dashboards** | Text-based latency visualization (Markdown-safe) | When latency data changes |
| `charts/accuracy-comparison.md` | **Presentations, dashboards** | A/B testing (4-way: test005→test006→test007→test009), eval scores, pipeline breakdown | When eval scores change |
| `EVAL-REVIEW.md` | **Internal quality audit** | Retroactive audit of reports/ structure and completeness | Per audit cycle |

## Data Sources

| Source | Format | Location |
|--------|--------|----------|
| Unified pipeline benchmark (50 cases) | Markdown | `eval-data/results/unified_pipeline_summary_*.md` |
| Per-query results | JSON | `eval-data/results/unified_pipeline_report_*.json` |
| Three-system comparison | Markdown | `eval-data/results/THREE_SYSTEMS_COMPARISON.md` |
| Performance benchmarks | Markdown | `eval-data/results/QUICK_PERFORMANCE_REPORT.md`, `PERFORMANCE_BENCHMARK.md` |
| GraphRAG integration docs | Markdown | `eval-data/results/GRAPH_RAG_INTEGRATION_SUMMARY.md`, `GRAPHRAG_PERFORMANCE_SUMMARY.md` |
| Langfuse traces & scores | API | Self-hosted Langfuse at `http://localhost:27491` |
| Test cases | JSON | `eval-data/cases/*.json` (8 files) |
| Test suite | Python | `tests/*.py` (37 files) |
| Code configs | Python | `src/core/config.py`, `src/graphrag/cache_manager.py` |

## Regenerating Reports

Charts and reports are currently **manually updated**. Auto-generation scripts pending.

---

*Last updated: 17/05/2026*
