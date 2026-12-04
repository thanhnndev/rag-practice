"""End-to-end evaluation: run every golden case through the chat pipeline and score the answers.

Run: uv run python -m src.eval.answer_eval   (writes evals/answer_report.md and answer_results.json)

Metrics:
- retrieval_hit: an expected article is among the retrieved sources
- citation_hit: the answer cites the expected document number and article
- amendment_hit: the answer names the amending document (amendment cases)
- correctness / faithfulness: judged by the LLM (0, 0.5, 1)
- refusal: out-of-scope questions are declined
"""
import argparse
import asyncio
import json
import re
import statistics
import sys
import time

from openai import OpenAI

from src.agent.agent import create_agent
from src.agent.streaming import agent_stream_generator
from src.api.chat_router import _agent_routing, _traced_route
from src.core import config
from src.core.langfuse_tracing import RequestTrace, score_trace, shutdown_tracing
from src.core.llm import completion_options, provider_settings
from src.eval.golden_set import GOLDEN_PATH

JUDGE_PROMPT = """Bạn chấm câu trả lời của trợ lý pháp luật giáo dục. Trả về JSON.

Câu hỏi: {question}
Đáp án tham chiếu: {reference}
Ngữ cảnh đã truy xuất:
{context}

Câu trả lời cần chấm:
{answer}

- "correctness": 1 nếu trả lời đúng ý đáp án tham chiếu (được đầy đủ hơn), 0.5 nếu đúng một phần, 0 nếu sai
  hoặc không trả lời. Với câu ngoài phạm vi: 1 nếu từ chối, 0 nếu trả lời nội dung.
- "faithfulness": 1 nếu mọi khẳng định pháp lý đều có trong ngữ cảnh (hoặc không khẳng định gì), 0.5 nếu có
  chi tiết nhỏ không có căn cứ, 0 nếu bịa đặt.
- "reason": một câu giải thích.
{{"correctness": 0, "faithfulness": 0, "reason": ""}}"""


async def ask(question: str) -> tuple[str, str, str | None]:
    """Answer one question exactly like the chat endpoint: (answer, retrieved context, trace id)."""
    trace = RequestTrace("chat", input=question, user_id="eval")
    try:
        response, intent, confidence = await _traced_route(question, False, "eval", None, trace)
        if response:
            trace.output = response
            return response, "", trace.trace_id
        tokens, context = [], []
        async for item in agent_stream_generator(
            agent=create_agent(), user_input=question, session_id=None, db=None, user_id="eval",
            trace_context=trace.context, **_agent_routing(intent, confidence),
        ):
            if isinstance(item, str):
                tokens.append(item)
            elif isinstance(item, dict) and item.get("type") == "tool_call_result":
                context.append(str(item["result"]))
        trace.output = "".join(tokens)
        return trace.output, "\n".join(context), trace.trace_id
    finally:
        trace.end()


def judge(client: OpenAI, case: dict, answer: str, context: str) -> dict:
    prompt = JUDGE_PROMPT.format(question=case["question"], reference=case["reference_answer"],
                                 context=context[:24000] or "(không có)", answer=answer[:6000])
    response = client.chat.completions.create(
        model=config.DEFAULT_MODEL, messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}, temperature=0, **completion_options(config.DEFAULT_MODEL),
    )
    try:
        data = json.loads(response.choices[0].message.content)
        return {"correctness": float(data["correctness"]), "faithfulness": float(data["faithfulness"]),
                "reason": data.get("reason", "")}
    except (KeyError, ValueError, TypeError):
        return {"correctness": None, "faithfulness": None, "reason": "judge output unreadable"}


def checks(case: dict, answer: str, context: str) -> dict:
    expected = case["expected"]
    result = {}
    if expected:
        result["retrieval_hit"] = any(
            re.search(rf"SOURCE: \[[^\]]*{re.escape(e['doc_number'])}\] > Điều {e['article']}\b", context)
            for e in expected)
        result["citation_hit"] = any(
            e["doc_number"] in answer and re.search(rf"Điều\s+{e['article']}\b", answer, re.IGNORECASE)
            for e in expected)
    if case.get("expected_amended_by"):
        result["amendment_hit"] = any(n in answer for n in case["expected_amended_by"])
    return {k: bool(v) for k, v in result.items()}


def mean(rows: list[dict], key: str) -> str:
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    return f"{statistics.mean(values):.2f}" if values else "-"


def report(rows: list[dict]) -> str:
    keys = ["retrieval_hit", "citation_hit", "amendment_hit", "correctness", "faithfulness"]
    lines = ["# Đánh giá câu trả lời (end-to-end)", "",
             f"{len(rows)} câu golden set, mô hình trả lời và chấm: {config.DEFAULT_MODEL}.",
             "Điểm correctness/faithfulness do LLM tự chấm, chưa được người kiểm duyệt.", "",
             "| Nhóm | Số câu | " + " | ".join(keys) + " | giây/câu |",
             "|---|---|" + "---|" * (len(keys) + 1)]
    for group in ["tất cả", *sorted({r["type"] for r in rows})]:
        selected = [r for r in rows if group in ("tất cả", r["type"])]
        lines.append(f"| {group} | {len(selected)} | " + " | ".join(mean(selected, k) for k in keys)
                     + f" | {mean(selected, 'seconds')} |")
    weak = [r for r in rows if r.get("correctness") is not None and r["correctness"] < 1
            or r.get("citation_hit") is False or "error" in r]
    lines += ["", "## Câu chưa đạt", ""]
    lines += [f"- **{r['id']}** — {r['question']}  \n  correctness {r.get('correctness')}, "
              f"citation {r.get('citation_hit')}: {r.get('reason') or r.get('error', '')}" for r in weak]
    return "\n".join(lines) + "\n"


async def run(limit: int | None, delay: float) -> None:
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))[:limit]
    client = OpenAI(**provider_settings(config.DEFAULT_MODEL), timeout=120)
    out = GOLDEN_PATH.parent
    rows = []
    for index, case in enumerate(cases, 1):
        started = time.perf_counter()
        row = {"id": case["id"], "type": case["type"], "question": case["question"]}
        try:
            answer, context, trace_id = await asyncio.wait_for(ask(case["question"]), 150)
            row["seconds"] = round(time.perf_counter() - started, 1)
            row.update(checks(case, answer, context))
            row.update(await asyncio.to_thread(judge, client, case, answer, context))
            row.update(answer=answer, trace_id=trace_id)
        except Exception as exc:
            row.update(error=f"{type(exc).__name__}: {exc}", correctness=0.0)
        rows.append(row)
        print(f"{index}/{len(cases)} {case['id']} correct={row.get('correctness')} "
              f"cite={row.get('citation_hit')} {row.get('error', '')}", flush=True)
        (out / "answer_results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "answer_report.md").write_text(report(rows), encoding="utf-8")
        await asyncio.sleep(delay)  # Cohere trial keys allow only a few rerank calls per minute
    shutdown_tracing()
    print(report(rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--delay", type=float, default=5.0)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(run(args.limit, args.delay))


if __name__ == "__main__":
    main()
