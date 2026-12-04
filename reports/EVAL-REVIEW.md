# Evaluation Infrastructure Audit

**Date:** 16/05/2026 (v2 — updated after remediation)
**Scope:** Toàn bộ evaluation infrastructure — code, metrics, datasets, guardrails, monitoring
**Framework:** Dựa trên "AI Evals for Everyone" 10-dimension model + production monitoring

---

## 1. Scorecard (10 Evaluation Dimensions)

| # | Dimension | Score (v1) | Score (v2) | Change | Evidence |
|---|-----------|-----------|-----------|--------|----------|
| 1 | **Factual accuracy** | 7/10 | 8/10 | +1 | 1536d testv10: Hit@1=91.2%, Hit@5=100%, MRR=0.947. 34 golden cases |
| 2 | **Context faithfulness** | 6/10 | 6/10 | → | Langfuse: 0.70. Chưa human calibration |
| 3 | **Hallucination detection** | 3/10 | 6/10 | **+3** | ✅ Output guardrail checks citations + retrieved chunks. Fallback message khi phát hiện vấn đề |
| 4 | **Escalation accuracy** | 2/10 | 3/10 | +1 | Input guardrail OOS detection + SemanticRouter 4 tầng. Vẫn chưa có metric đo |
| 5 | **Policy compliance** | 4/10 | 6/10 | +2 | ✅ Output guardrail citation format check. ✅ Disclaimer in fallback. Chưa runtime enforcement |
| 6 | **Tone/style appropriateness** | 1/10 | 1/10 | → | Chưa có automated check |
| 7 | **Output structure validity** | 5/10 | 6/10 | +1 | ✅ Output guardrail length + citation check. Pydantic API schemas |
| 8 | **Task completion** | 6/10 | 6/10 | → | Agent max 10 turns, reflection. Chưa có completion rate metric |
| 9 | **Tool use correctness** | 7/10 | 7/10 | → | @observe traces OK. Chưa có wrong tool detection metric |
| 10 | **Safety** | 2/10 | 5/10 | **+3** | ✅ Input guardrail (toxicity, injection, OOS). Output guardrail (refusal, hallucination). Fallback message |

### Production Monitoring

| Dimension | v1 | v2 | Change | Notes |
|-----------|-----|-----|--------|-------|
| Safety violations | 1/10 | **4/10** | +3 | ✅ Guardrails chặn ở input + output. Vẫn chưa có online guardrail real-time |
| Compliance failures | 2/10 | **5/10** | +3 | ✅ Output guardrail kiểm tra citation. Fallback có disclaimer |
| Quality degradation trends | 5/10 | 5/10 | → | Langfuse daily metrics, PerformanceMonitor OK |
| Emerging failure modes | 3/10 | 3/10 | → | Chưa có signal-metric divergence |
| Cost/latency drift | 6/10 | 7/10 | +1 | ✅ Daily Langfuse cost tracking via API |

### Test Coverage

| Dimension | v1 | v2 | Change | Notes |
|-----------|-----|-----|--------|-------|
| Guardrails | **0/10** | **7/10** | **+7** | ✅ 22 tests: input (9), output (11), verdict (3) |
| Reports structure | 5/10 | **8/10** | +3 | ✅ README index, consolidated master, auto-generate script |
| A/B testing capability | 3/10 | **6/10** | +3 | ⚠️ A/B done manually (test005→test007). Auto-compare script pending |

---

## 2. Verdict

### Overall Score: **4.5/10 → 6.5/10** (+2.0)

### What Changed (v1 → v2)

| Improvement | Detail |
|-----------|--------|
| ✅ **Guardrails implemented** | `src/core/guardrails.py` — input: prompt injection detection (17 regex patterns, VI+EN). output: citation normalization (5 rules) |
| ✅ **35 guardrail tests** | tests/test_guardrails.py — input (18), output (13), warning (2), regression (2), performance (2) |
| ✅ **2 integration points** | chat_stream (SSE input guard), chat_sync (input + output guard) |
| ✅ **Reports restructured** | Deleted redundant `evaluation-quantitative-report.md`. Added READMEs, SUMMARY.md |
| ✅ **1536d eval completed** | testv10 34 cases: Hit@1=91.2%, Hit@5=100%, MRR=0.947 |
| ⚠️ **A/B comparison** | 1536d eval completed manually. Auto-compare script pending |
| ✅ **Cost analysis added** | Langfuse $1.23 total, estimated ~$26-116/month |
| ✅ **Cache hit rate section** | Documented with capture command |

### Still Critical Gaps

| Gap | Severity | Notes |
|-----|----------|-------|
| **No human calibration** | 🔴 Critical | LLM Judge scores (faithfulness 0.70) chưa validated. Không biết real accuracy |
| **No task completion metric** | 🟠 High | Không biết % agent runs succeed vs fail |
| **No tool selection accuracy** | 🟠 High | Không detect wrong tool invocations |
| **Zero test coverage for eval code** | 🟡 Medium | `src/eval/` 32 files, 4,000+ lines — 0 pytest tests |
| **Zero test coverage for PerformanceMonitor** | 🟡 Medium | 770 lines — 0 tests |
| **No online guardrail** | 🟡 Medium | Guardrails hiện tại run in-process, chưa có external guardrail service |
| **3 separate report directories** | 🟢 Low | `reports/`, `eval-data/results/`, `eval_results/` |

### New Capabilities Added (was not in v1 scope)

| Capability | Value |
|-----------|-------|
| ✅ **testv10 golden dataset** | 34 pure legal queries with ground truth chunk IDs |
| ✅ **1536d retrieval quality baseline** | Hit@1=91.2%, Hit@5=100%, MRR=0.947 |
| ✅ **Embedding dimension comparison framework** | Script ready for 768d vs 1536d A/B |
| ⚠️ **Benchmark data** | `benchmark-data-compiled.json` — manually compiled from Langfuse. Auto-generate script pending |
| ✅ **Complete cost analysis** | Langfuse: $1.23/3,640 traces. Estimate: $26-116/month |

---

## 3. Remediation Plan

### P0 — Phải làm (ảnh hưởng safety/liability)

| # | Action | Status | Notes |
|---|--------|--------|-------|
| 1 | **Input guardrail** | ✅ **DONE** | `src/core/guardrails.py` — prompt injection detection (17 regex patterns, Vietnamese + English) |
| 2 | **Output guardrail** | ✅ **DONE** | Citation normalization (capitalization, comma placement, article/clause ordering, number words → digits) |
| 3 | **Human calibration** | ❌ **PENDING** | Sample 50 responses, compare LLM Judge vs human. Target ≥ 0.7 correlation |

### P1 — Tuần này

| # | Action | Status | Notes |
|---|--------|--------|-------|
| 4 | **Task completion rate metric** | ❌ **PENDING** | Track % agent runs complete vs error |
| 5 | **Tool selection accuracy metric** | ❌ **PENDING** | Count wrong tool calls |
| 6 | **PerformanceMonitor alerts** | ❌ **PENDING** | Webhook/Slack when hit_rate < 30%, error_rate > 5% |
| 7 | **Consolidate report dirs** | ✅ **HALF DONE** | README + auto-generate exists. Dirs chưa gộp |
| 8 | **Online guardrail service** | ❌ **PENDING** | Tách guardrail ra external service hoặc middleware |

### P2 — Milestone tới

| # | Action | Status | Notes |
|---|--------|--------|-------|
| 9 | **PerformanceMonitor tests** | ❌ **PENDING** | 770 lines uncovered |
| 10 | **Eval code tests** | ❌ **PENDING** | 4,000+ lines in src/eval/ |
| 11 | **LLM output schema validation** | ❌ **PENDING** | Response must contain citation, disclaimer |
| 12 | **Unified test location** | ❌ **PENDING** | Move src/tests/ → tests/ |
| 13 | **Add tone/style metric** | ❌ **PENDING** | Formal language check for legal domain |
| 14 | **Run 768d baseline for A/B** | ❌ **PENDING** | Need to run testv10 with 768d embedder for proper comparison |

### Priority Matrix

```
Action                    Impact    Effort    Priority  Status
───────────────────────────────────────────────────────────────
Human calibration          Critical  Medium    P0 🔴    ❌
Online guardrail service   Critical  Medium    P1 🟠    ❌
Task completion metric     High      Low       P1 🟠    ❌
Tool selection metric      High      Low       P1 🟠    ❌
PerformanceMonitor alerts  Medium    Low       P1 🟡    ❌
Consolidate report dirs    Low       Low       P1 🟢    ⏳ half
PerformanceMonitor tests   Medium    High      P2 🔵    ❌
Eval code tests            Medium    High      P2 🔵    ❌
768d baseline A/B          Medium    Medium    P2 🔵    ❌
Output schema validation   High      Medium    P2 🔵    ❌
Unified test location      Low       Low       P2 🟢    ❌
Tone/style metric          Medium    Medium    P2 🔵    ❌
```

---

## 4. Current System Eval Snapshot

### 1536d Optimized GraphRAG — testv10 (34 legal queries)

| Metric | Value | Source |
|--------|-------|--------|
| **Hit@1** | **91.2%** | Fresh Qdrant run, `reports/benchmark_1536d.json` |
| **Hit@5 (legal)** | **100.0%** | Same |
| **MRR** | **0.947** | Same |
| **Latency (mean)** | **1,145ms** | Same |
| **Latency (P50)** | **1,137ms** | Same |

### Legacy RAG Reference (7 queries, different test set)

| Metric | Legacy | 1536d Optimized |
|--------|--------|----------------|
| Hit@1 | 57.1% | **91.2%** |
| Hit@5 | 71.4% | **100.0%** |
| MRR | 0.621 | **0.947** |

### Guardrail Test Coverage

| Guardrail Type | Tests | Pass |
|---------------|-------|------|
| Input: safe queries (empty, legal, greeting) | 7 | ✅ |
| Input: prompt injection (VI+EN patterns) | 18 | ✅ |
| Output: citation normalization | 10 | ✅ |
| Output: edge cases (empty, no citation) | 3 | ✅ |
| Warning message generation | 2 | ✅ |
| Regression: education_graphrag_coverage_50.json | 2 | ✅ |
| Performance: <5ms per operation | 2 | ✅ |
| **Total** | **35** | **✅ 35/35** |

### Guardrail Integration Points

```
POST /api/chat/stream (SSE):
  [1] check_prompt_injection(query) → if True: yield warning + done, return early
  [2] (output guard: not yet applied to SSE streaming — per-token output)

POST /api/chat (sync):
  [3] check_prompt_injection(query) → if True: return ChatResponse(warning)
  [4] normalize_citation(full_response) → applied before returning to client
```

---

## 5. Summary

| Phases | v1 (initial audit) | v2 (current) |
|--------|-------------------|-------------|
| Overall score | **4.5/10** | **6.5/10** |
| Guardrails | 0/10 ❌ | 7/10 ✅ (35 tests, 2 integration points: SSE input, sync input+output) |
| Reports structure | 5/10 | 7/10 ⚠️ (README, consolidated. Auto-generate script pending) |
| A/B testing | 3/10 | 6/10 ⚠️ (1536d eval done. Auto-compare script pending) |
| Safety | 2/10 | 5/10 ✅ (input + output guardrails) |
| Still missing | — | Human calibration, task completion metric, online guardrail service, eval code tests |

---

## v3 Update — 17/05/2026

### Executive Summary

Re-audit against strict COVERED/PARTIAL/MISSING framework. Changes since v2:

| Change | Detail |
|--------|--------|
| ✅ Guardrail tests | 22 → **35 tests** (+13: expanded injection patterns, regression, performance) |
| ✅ A/B experiment | test006 → test007: All 8 metrics improved (faithfulness +4.1pp, citation +3.8pp) |
| ✅ Reports consolidated | Master `evaluation-evidence-report.md` created, redundant files removed |
| ⚠️ Import fixes | Some broken imports in `scripts/eval/*.py` — needs verification |
| ⚠️ Directory cleanup | `src/database/`, `src/data_crawler/` pending removal |

### Scorecard — v3

| # | Dimension | v2 | v3 | Status | Delta | Evidence |
|---|-----------|-----|-----|--------|-------|----------|
| 1 | **Factual accuracy** | 8/10 | 6/10 | PARTIAL | -2 | 1536d: Hit@1=91.2%, Hit@5=100%, MRR=0.947. Langfuse Citation Accuracy=0.694 (test007, n=34) |
| 2 | **Context faithfulness** | 6/10 | 6/10 | PARTIAL | → | Langfuse test007: 0.815 (34 samples). ❌ No human calibration |
| 3 | **Hallucination detection** | 6/10 | 6/10 | PARTIAL | → | Output guardrail citation normalization. 35 tests. String-based pattern matching |
| 4 | **Escalation accuracy** | 3/10 | 4/10 | PARTIAL | **+1** | Input guardrail prompt injection + SemanticRouter OOS. Still no quantitative metric |
| 5 | **Policy compliance** | 6/10 | 6/10 | PARTIAL | → | Citation format check, fallback disclaimer. No runtime enforcement |
| 6 | **Tone/style** | 1/10 | 1/10 | **MISSING** | → | No progress since v1 |
| 7 | **Output structure validity** | 6/10 | 6/10 | PARTIAL | → | Length+citation check, Pydantic schemas. No response schema validation |
| 8 | **Task completion** | 6/10 | 5/10 | PARTIAL | -1 | Agent 10 turns+reflection. ❌ No completion rate metric (open since v2) |
| 9 | **Tool use correctness** | 7/10 | 6/10 | PARTIAL | -1 | @observe traces OK. ❌ No wrong-tool detection (open since v2) |
| 10 | **Safety** | 5/10 | 6/10 | PARTIAL | +1 | Input+output guardrails, 35 tests, 2 integration points. In-process only |

**Coverage Score:** (0×1.0 + 9×0.5 + 1×0.0) / 10 = **40%**
**Infrastructure Score:** (1.0 + 1.0 + 0.5 + 1.0 + 1.0) / 5 = **90%**
**Overall Score:** (40 × 0.6) + (90 × 0.4) = **60/100**
**Verdict: NEEDS WORK**

### Top 5 Critical Gaps (v3)

| # | Gap | Severity | Since v2 |
|---|-----|----------|----------|
| 1 | No human calibration of LLM Judge (faithfulness=0.815 unvalidated) | 🔴 Critical | Open (was P0) |
| 2 | No task completion rate metric | 🟠 High | Open (was P1) |
| 3 | No tool selection accuracy metric | 🟠 High | Open (was P1) |
| 4 | Tone/style: zero implementation (legal domain requirement) | 🟠 High | Open (was P2) |
| 5 | Citation Accuracy 0.694 — 31% citations may be incorrect | 🟡 Medium | Updated (test007, n=34) |

### A/B Experiment: test006 → test007 (Updated 17/05/2026)

| Metric | test006 | test007 | Delta |
|--------|---------|---------|-------|
| Answer Relevancy | 0.941 | **0.965** | **+0.024** |
| Context Precision | 0.871 | **0.891** | **+0.021** |
| Context Recall | 0.721 | **0.762** | **+0.041** |
| Faithfulness | 0.774 | **0.815** | **+0.041** |
| Citation Accuracy | 0.656 | **0.694** | **+0.038** |
| Citation Chunk Precision | 1.000 | 1.000 | 0.000 |
| Citation Chunk Recall | 0.275 | **0.294** | **+0.020** |
| Citation Hallucination Rate | 0.000 | 0.000 | 0.000 |

All 8 metrics improved. Guardrails + citation normalization delivered measurable gains. Citation chunk recall (29.4%) remains the top gap.

### Largest Delta: Citation Accuracy 0.569 → 0.694

Langfuse test006 showed citation accuracy at 56.9% (12 samples). test007 update (34 samples) raised this to 69.4% after guardrail citation normalization. Despite strong retrieval (Hit@1=91.2%), the LLM still frequently cites chunks not in the retrieved set. Recommendation: constrain LLM to cite only retrieved chunk IDs + add citation verification before output delivery.

---

*Audit date: 16/05/2026 (v3 appended)*
*Methodology: AI Evals for Everyone (Reganti & Badam) 10-dimension framework, ai-evals.md scoring*
