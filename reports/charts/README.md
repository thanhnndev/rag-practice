# charts/ — Visual Evaluation Charts

## Format

All charts are **text-based** (Markdown-compatible, no external image dependencies):

- `█` blocks for bar charts (proportional to value)
- Code blocks for tables and comparisons
- No Mermaid diagrams (not supported in all Markdown renderers)

## Files

| File | Content | When to Update |
|------|---------|----------------|
| `latency-comparison.md` | Per-step latency (3 systems), cache performance, Langfuse trace volume | When benchmarks re-run |
| `accuracy-comparison.md` | Agent pipeline latency, A/B testing (before/after), LLM Judge scores, Hit@K, category breakdown, difficulty breakdown, three-system comparison, dataset trends | When eval scores or benchmark data change |

## Data Sources

- Langfuse API (`http://localhost:27491/api/public/`)
- `reports/benchmark-data-compiled.json`
- `reports/evaluation-evidence-report.md`

Charts are manually generated from `reports/benchmark-data-compiled.json` and Langfuse API data.

---

*Last updated: 17/05/2026*
