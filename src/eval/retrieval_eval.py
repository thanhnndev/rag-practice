"""Compare retrieval strategies on the golden set (article-level hit@k and MRR).

Run: uv run python -m src.eval.retrieval_eval
Strategies: dense -> hybrid (dense + BM25) -> legal (hybrid + query analysis) -> rerank.
Writes evals/retrieval_report.md and evals/retrieval_results.json.
"""
import argparse
import json
import sys
import time

from src.core.langfuse_tracing import observe, shutdown_tracing
from src.eval.golden_set import GOLDEN_PATH
from src.services import legal_retrieval as lr
from src.services.embedder import get_embedder

TOP_K = 10
STRATEGIES = ["dense", "hybrid", "legal", "rerank"]


def dense(query: str) -> list[dict]:
    store = lr._store()
    points = store.client.query_points(store.collection_name, query=get_embedder().embed_query(query),
                                       limit=TOP_K * 2, with_payload=True).points
    return [{"metadata": p.payload} for p in points]


SEARCH = {
    "dense": dense,
    "hybrid": lambda q: lr.search_chunks(q, TOP_K * 2, rerank=False, analyze=False),
    "legal": lambda q: lr.search_chunks(q, TOP_K * 2, rerank=False),
    "rerank": lambda q: lr.search_chunks(q, TOP_K, rerank=True),
}


def first_rank(hits: list[dict], expected: list[dict]) -> int | None:
    """1-based rank of the first expected article, counting each article once."""
    wanted = {(e["doc_number"], e["article"]) for e in expected}
    seen: list[tuple] = []
    for hit in hits:
        key = (hit["metadata"]["doc_number"], hit["metadata"].get("article_number"))
        if key not in seen:
            seen.append(key)
            if key in wanted:
                return len(seen) if len(seen) <= TOP_K else None
    return None


def metrics(ranks: list[int | None]) -> dict:
    total = len(ranks) or 1
    return {
        "hit@1": sum(r == 1 for r in ranks) / total,
        "hit@3": sum(bool(r) and r <= 3 for r in ranks) / total,
        "hit@5": sum(bool(r) and r <= 5 for r in ranks) / total,
        "mrr@10": sum(1 / r for r in ranks if r) / total,
    }


@observe(name="retrieval_eval_case")
def run_case(strategy: str, question: str) -> list[dict]:
    """One trace per case and strategy, instead of one per retrieval step."""
    return SEARCH[strategy](question)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strategies", nargs="+", default=STRATEGIES, choices=STRATEGIES)
    parser.add_argument("--rerank-delay", type=float, default=6.5, help="seconds between Cohere calls (trial key)")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cases = [c for c in json.loads(GOLDEN_PATH.read_text(encoding="utf-8")) if c["expected"]]
    ranks: dict[str, dict[str, int | None]] = {}
    reranked = 0
    for strategy in args.strategies:
        ranks[strategy] = {}
        for case in cases:
            if strategy == "rerank":
                time.sleep(args.rerank_delay)
            hits = run_case(strategy, case["question"])
            reranked += any("rerank_score" in h for h in hits)
            ranks[strategy][case["id"]] = first_rank(hits, case["expected"])
        print(strategy, metrics(list(ranks[strategy].values())), flush=True)

    shutdown_tracing()
    types = sorted({c["type"] for c in cases})
    lines = ["# Đánh giá retrieval", "",
             f"{len(cases)} câu hỏi có đáp án (cấp Điều), top {TOP_K}.", "",
             "| Chiến lược | Nhóm | hit@1 | hit@3 | hit@5 | MRR@10 |", "|---|---|---|---|---|---|"]
    for strategy in args.strategies:
        for group in ["tất cả", *types]:
            values = [ranks[strategy][c["id"]] for c in cases if group in ("tất cả", c["type"])]
            m = metrics(values)
            lines.append(f"| {strategy} | {group} | " + " | ".join(f"{v:.2f}" for v in m.values()) + " |")
    if "rerank" in args.strategies:
        lines += ["", f"Số truy vấn thực sự được Cohere rerank: {reranked}/{len(cases)}."]
    out = GOLDEN_PATH.parent
    (out / "retrieval_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "retrieval_results.json").write_text(json.dumps(ranks, indent=1), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
