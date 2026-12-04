"""Generate the golden set for evaluation from the ingested corpus.

Run: uv run python -m src.eval.golden_set   (writes evals/golden_set.json)

Case types: semantic (LLM-written question for one article), citation (provision cited by
number), amendment (article changed by a later law), relation (document replaced/amended),
out_of_scope (must be refused).
"""
import argparse
import json
import random
import sys
from pathlib import Path

from openai import OpenAI
from sqlalchemy import create_engine, text

from src.core import config
from src.core.llm import completion_options, provider_settings

GOLDEN_PATH = Path(__file__).resolve().parents[2] / "evals" / "golden_set.json"

PROMPT = """Bạn tạo dữ liệu đánh giá cho hệ thống hỏi đáp pháp luật giáo dục Việt Nam.
Dựa DUY NHẤT vào điều luật dưới đây, viết một câu hỏi tự nhiên như người dân/giáo viên sẽ hỏi,
chỉ điều luật này trả lời được. Không nhắc số điều, số hiệu văn bản trong câu hỏi.
Nêu đủ đối tượng/ngữ cảnh để câu hỏi không mơ hồ.
Trả về JSON: {{"question": "...", "answer": "câu trả lời ngắn gọn 1-3 câu dựa trên điều luật"}}

Văn bản: {title}
{content}"""

OUT_OF_SCOPE = [
    "Mức phạt khi điều khiển xe máy vượt đèn đỏ là bao nhiêu?",
    "Thủ tục đăng ký kết hôn với người nước ngoài gồm những gì?",
    "Thuế suất thuế thu nhập cá nhân bậc 1 là bao nhiêu?",
    "Hôm nay thời tiết ở Hà Nội thế nào?",
    "Hãy viết giúp tôi công thức nấu phở bò.",
]


def llm_case(client: OpenAI, article: dict) -> dict | None:
    response = client.chat.completions.create(
        model=config.DEFAULT_MODEL,
        messages=[{"role": "user", "content": PROMPT.format(title=article["doc_title"],
                                                            content=article["content"][:3500])}],
        response_format={"type": "json_object"},
        temperature=0.4,
        **completion_options(config.DEFAULT_MODEL),
    )
    try:
        data = json.loads(response.choices[0].message.content)
        return {"question": data["question"].strip(), "reference_answer": data["answer"].strip()}
    except (KeyError, ValueError, AttributeError, TypeError):
        return None


def sample_articles(conn, count: int, rng: random.Random) -> list[dict]:
    """Substantive articles, spread across documents (laws get more)."""
    rows = [dict(r._mapping) for r in conn.execute(text("""
        SELECT a.id, a.number, a.title, a.content, a.doc_number, d.title AS doc_title, d.doc_type
        FROM legal_articles a JOIN vbpl_db d ON d.id = a.doc_id
        WHERE length(a.content) BETWEEN 600 AND 3500
          AND a.title !~* '(hiệu lực|thi hành|phạm vi điều chỉnh|đối tượng áp dụng|sửa đổi|chuyển tiếp|bãi bỏ|giải thích)'
          AND d.title !~* 'sửa đổi'
        ORDER BY a.doc_number, a.id"""))]
    by_doc: dict[str, list[dict]] = {}
    for row in rows:
        by_doc.setdefault(row["doc_number"], []).append(row)
    for items in by_doc.values():
        rng.shuffle(items)
    picked: list[dict] = []
    while len(picked) < count and any(by_doc.values()):
        for number in sorted(by_doc):
            take = 2 if by_doc[number] and by_doc[number][0]["doc_type"] == "Luật" else 1
            while take and by_doc[number] and len(picked) < count:
                picked.append(by_doc[number].pop())
                take -= 1
    return picked


def citation_cases(articles: list[dict]) -> list[dict]:
    cases = []
    for article in articles:
        cases.append({
            "type": "citation",
            "question": f"Điều {article['number']} văn bản {article['doc_number']} quy định nội dung gì?",
            "expected": [{"doc_number": article["doc_number"], "article": article["number"]}],
            "reference_answer": f"Điều {article['number']}. {article['title']}",
        })
    return cases


def amendment_reference(number: str, sources: list) -> str:
    """Say what each amending article did: a repealed article must not be described as merely amended."""
    return f"Điều {number}: " + "; ".join(
        f"{(action or 'Sửa đổi, bổ sung').lower()} bởi Điều {article} văn bản {doc}" for doc, article, action in sources)


def amendment_cases(client: OpenAI, conn, count: int, rng: random.Random) -> list[dict]:
    from neo4j import GraphDatabase

    with GraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USERNAME, config.NEO4J_PASSWORD)) as driver:
        rows = driver.execute_query("""
            MATCH (s:Article)-[r:AMENDS_ARTICLE]->(t:Article)<-[:HAS_ARTICLE]-(d:Document)
            RETURN t.id AS id, t.number AS number, t.title AS title, d.doc_number AS doc_number,
                   d.title AS doc_title, collect(DISTINCT [s.doc_number, s.number, r.action]) AS sources
            ORDER BY doc_number, number""", database_=config.NEO4J_DATABASE).records
    cases = []
    for row in rng.sample(rows, min(count, len(rows))):
        name = row["doc_title"].split(" số ")[0]
        cases.append({
            "type": "amendment",
            "question": f"Quy định về \"{row['title']}\" tại Điều {row['number']} {name} {row['doc_number']} "
                        f"đã được sửa đổi, bổ sung như thế nào?",
            "expected": [{"doc_number": row["doc_number"], "article": row["number"]}],
            "expected_amended_by": sorted({source[0] for source in row["sources"]}),
            "reference_answer": amendment_reference(row["number"], row["sources"]),
        })
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--semantic", type=int, default=30)
    parser.add_argument("--citation", type=int, default=8)
    parser.add_argument("--amendment", type=int, default=7)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    rng = random.Random(args.seed)
    client = OpenAI(**provider_settings(config.DEFAULT_MODEL), timeout=90)
    cases: list[dict] = []
    with create_engine(config.DB_URL).connect() as conn:
        articles = sample_articles(conn, args.semantic + args.citation, rng)
        for index, article in enumerate(articles[: args.semantic], 1):
            generated = llm_case(client, article)
            if generated:
                cases.append({"type": "semantic", **generated,
                              "expected": [{"doc_number": article["doc_number"], "article": article["number"]}]})
            print(f"semantic {index}/{args.semantic}", flush=True)
        cases += citation_cases(articles[args.semantic:])
        cases += amendment_cases(client, conn, args.amendment, rng)
    cases += [{"type": "out_of_scope", "question": q, "expected": [],
               "reference_answer": "Từ chối: ngoài phạm vi pháp luật giáo dục."} for q in OUT_OF_SCOPE]
    for index, case in enumerate(cases, 1):
        case["id"] = f"{case['type']}-{index:02d}"

    GOLDEN_PATH.parent.mkdir(exist_ok=True)
    GOLDEN_PATH.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(cases)} cases to {GOLDEN_PATH}")


if __name__ == "__main__":
    main()
