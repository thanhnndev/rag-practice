"""Legal-aware advanced retrieval.

query analysis (document / article / point in time)
-> dense + BM25 hybrid search (RRF), plus a filtered search for cited provisions
-> Cohere rerank
-> small-to-big: expand each hit to its parent article
-> graph expansion: amendments of that article and relations of its document (Neo4j)
"""
import logging
import re
import unicodedata
from functools import lru_cache

from qdrant_client import models
from sqlalchemy import create_engine, text

from src.core.config import DB_URL, NEO4J_DATABASE, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USERNAME
from src.core.langfuse_tracing import get_current_span, observe
from src.ingest.legal_parser import DOC_NUMBER_RE, date_int
from src.services.embedder import get_embedder
from src.services.reranker import get_reranker
from src.services.vector_store import QdrantStore

logger = logging.getLogger(__name__)

CANDIDATES = 30
PARENT_CHARS = 4000
AMENDMENT_CHARS = 1500
RELATION_LABELS = {
    "AMENDS": ("sửa đổi, bổ sung", "được sửa đổi, bổ sung bởi"),
    "REPLACES": ("thay thế", "bị thay thế bởi"),
    "REVOKES": ("bãi bỏ", "bị bãi bỏ bởi"),
    "GUIDES": ("quy định chi tiết, hướng dẫn", "được hướng dẫn bởi"),
}


@lru_cache(maxsize=1)
def _store() -> QdrantStore:
    return QdrantStore()


@lru_cache(maxsize=1)
def _engine():
    return create_engine(DB_URL, pool_pre_ping=True)


@lru_cache(maxsize=1)
def _graph():
    from neo4j import GraphDatabase

    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))


def _norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value or "").lower().split())


@lru_cache(maxsize=1)
def _catalogue() -> tuple[dict, ...]:
    with _engine().connect() as conn:
        rows = conn.execute(text("SELECT id, title, doc_type, doc_number, issue_date FROM vbpl_db"))
        return tuple(dict(r._mapping) for r in rows)


def _law_name(title: str) -> tuple[str, bool]:
    """('luật giáo dục đại học', is_amending_law) from a law title."""
    amending = _norm(title).startswith("luật sửa đổi")
    if amending:
        found = re.search(r"của (luật .+)", _norm(title))
        title = found[1] if found else title
    return re.split(r"\s+số\s+\d|[.;,]", _norm(title))[0].strip(), amending


def _resolve_law(q: str, catalogue, as_of: int | None) -> list[str]:
    """Resolve "Luật Giáo dục (năm) 2019" to document numbers; the longest quoted name wins."""
    laws = []
    for doc in catalogue:
        if doc["doc_type"] != "Luật" or (as_of and (date_int(doc["issue_date"]) or 0) > as_of):
            continue
        name, amending = _law_name(doc["title"])
        if name in q:
            laws.append((name, amending, date_int(doc["issue_date"]) or 0, doc["doc_number"]))
    if not laws:
        return []
    name = max((law[0] for law in laws), key=len)
    laws = [law for law in laws if law[0] == name]
    cited = re.search(re.escape(name) + r"\s*(?:năm\s*|số\s*)?((?:19|20)\d\d)", q)
    same_year = [law for law in laws if cited and law[2] // 10000 == int(cited[1])]
    originals = sorted((law for law in laws if not law[1]), key=lambda law: law[2], reverse=True)
    if not same_year:
        return [(originals or laws)[0][3]]
    chosen = [law[3] for law in same_year]
    if all(law[1] for law in same_year):  # an amending law: include the law it amends
        chosen += [law[3] for law in originals if law[2] < same_year[0][2]][:1]
    return chosen


@observe(name="analyze_query")
def analyze_query(query: str) -> dict:
    """Extract the cited document(s), article number and point in time."""
    q = _norm(query)
    as_of = None
    if m := re.search(r"(?:tại thời điểm|tính đến|vào)\s+(?:ngày\s+)?(\d{1,2})/(\d{1,2})/((?:19|20)\d\d)", q):
        as_of = int(f"{m[3]}{int(m[2]):02d}{int(m[1]):02d}")
    elif m := re.search(r"(?:tại thời điểm|tính đến|vào)\s+năm\s+((?:19|20)\d\d)", q):
        as_of = int(f"{m[1]}1231")

    catalogue = _catalogue()
    numbers = {n.upper() for n in DOC_NUMBER_RE.findall(unicodedata.normalize("NFC", query))}
    doc_numbers = [d["doc_number"] for d in catalogue if d["doc_number"].upper() in numbers]
    if not doc_numbers:
        doc_numbers = _resolve_law(q, catalogue, as_of)
    article = re.search(r"\bđiều\s+(\d+[a-zđ]?)\b", q)
    return {"doc_numbers": doc_numbers, "article": article[1] if article else None, "as_of": as_of}


def _filter(doc_numbers=None, article=None, as_of=None) -> models.Filter | None:
    must = []
    if doc_numbers:
        must.append(models.FieldCondition(key="doc_number", match=models.MatchAny(any=list(doc_numbers))))
    if article:
        must.append(models.FieldCondition(key="article_number", match=models.MatchValue(value=article)))
    if as_of:
        must.append(models.FieldCondition(key="effective_date_int", range=models.Range(lte=as_of)))
    return models.Filter(must=must) if must else None


def _summary(items: list[dict]) -> list[dict]:
    """Compact view of hits for traces."""
    return [{"source": i["metadata"].get("breadcrumb"), "score": i.get("rerank_score", i.get("score"))}
            for i in items]


@observe(name="hybrid_search", as_type="retriever", capture_input=False, capture_output=False)
def _hybrid(vector: list[float], query: str, limit: int, flt) -> list[dict]:
    points = _store().hybrid_search(vector, query, limit=limit, filters=flt)
    hits = [{"id": str(p.id), "content": p.payload["content"], "score": p.score, "metadata": p.payload}
            for p in points]
    get_current_span().update(
        input={"query": query, "limit": limit, "filter": flt.model_dump(exclude_none=True) if flt else None},
        output=_summary(hits),
    )
    return hits


def search_chunks(query: str, top_k: int = 5, *, rerank: bool = True, analyze: bool = True) -> list[dict]:
    """Ranked chunks as {content, score, metadata}. Provisions cited by number come first."""
    info = analyze_query(query) if analyze else {"doc_numbers": [], "article": None, "as_of": None}
    vector = get_embedder().embed_query(query)

    def run(limit: int, flt) -> list[dict]:
        return _hybrid(vector, query, limit, flt)

    pinned = []
    if info["doc_numbers"] and info["article"]:
        pinned = run(3, _filter(info["doc_numbers"], info["article"], info["as_of"]))
    candidates = run(CANDIDATES, _filter(as_of=info["as_of"]))
    if info["doc_numbers"]:
        candidates = run(CANDIDATES // 2, _filter(info["doc_numbers"], as_of=info["as_of"])) + candidates

    seen = {c["id"] for c in pinned}
    pool = []
    for item in candidates:
        if item["id"] not in seen:
            seen.add(item["id"])
            pool.append(item)

    remaining = top_k - len(pinned)
    if remaining <= 0:
        return pinned[:top_k]
    if rerank and len(pool) > remaining:
        pool = get_reranker().rerank(query, pool, top_n=remaining)
    return pinned + pool[:remaining]


@observe(name="expand_parent_articles", capture_output=False)
def _parent_articles(article_ids: list[str]) -> dict[str, str]:
    with _engine().connect() as conn:
        rows = conn.execute(text("SELECT id, content FROM legal_articles WHERE id = ANY(:ids)"),
                            {"ids": article_ids})
        return {r.id: r.content for r in rows}


@observe(name="expand_amendment_graph", as_type="retriever")
def _graph_context(article_ids: list[str], doc_ids: list[str]) -> tuple[dict, dict]:
    amendments: dict[str, list[dict]] = {}
    relations: dict[str, list[str]] = {}
    try:
        with _graph().session(database=NEO4J_DATABASE) as session:
            for record in session.run(
                """
                MATCH (s:Article)-[r:AMENDS_ARTICLE]->(t:Article) WHERE t.id IN $ids
                OPTIONAL MATCH (s)-[:HAS_CLAUSE]->(k:Clause {number: r.source_clause})
                RETURN t.id AS target, r.action AS action, r.clauses AS clauses, r.points AS points,
                       s.doc_number AS doc_number, s.number AS article, r.source_clause AS clause,
                       r.effective_date AS effective_date, coalesce(k.content, s.content) AS content
                ORDER BY target, doc_number, clause
                """,
                ids=article_ids,
            ):
                amendments.setdefault(record["target"], []).append(record.data())
            for record in session.run(
                """
                MATCH (a:Document)-[r:AMENDS|REPLACES|REVOKES|GUIDES]-(b:Document) WHERE a.id IN $ids
                RETURN a.id AS id, type(r) AS type, startNode(r) = a AS outgoing,
                       b.doc_type AS doc_type, b.doc_number AS doc_number, b.issue_date AS issue_date
                ORDER BY id, outgoing, type, right(b.issue_date, 4) DESC
                """,
                ids=doc_ids,
            ):
                direction = RELATION_LABELS[record["type"]][0 if record["outgoing"] else 1]
                line = f"{direction}: {record['doc_type']} {record['doc_number']} ({record['issue_date']})"
                relations.setdefault(record["id"], []).append(line)
    except Exception as exc:  # the graph enriches the answer; search still works without it
        logger.warning("graph_context_error: %s", exc)
    return amendments, relations


@observe(name="legal_retrieval", as_type="retriever", capture_output=False)
def retrieve(query: str, top_k: int = 5, *, rerank: bool = True) -> list[dict]:
    """Search, then expand hits to whole articles with amendment and validity context.

    Returns one entry per article: {content, score, metadata, article_text, amendments, relations}.
    """
    hits = search_chunks(query, top_k * 2, rerank=rerank)
    grouped: dict[str, dict] = {}
    for hit in hits:
        key = hit["metadata"].get("article_id") or hit["id"]
        if key not in grouped and len(grouped) < top_k:
            grouped[key] = hit
    if not grouped:
        return []
    parents = _parent_articles(list(grouped))
    amendments, relations = _graph_context(list(grouped), [h["metadata"]["id"] for h in grouped.values()])
    results = []
    for article_id, hit in grouped.items():
        parent = parents.get(article_id, "")
        results.append({
            **hit,
            "article_text": parent if 0 < len(parent) <= PARENT_CHARS else hit["content"],
            "amendments": amendments.get(article_id, []),
            "relations": relations.get(hit["metadata"]["id"], [])[:8],
        })
    get_current_span().update(output=[
        {"source": r["metadata"]["breadcrumb"], "amendments": len(r["amendments"])} for r in results
    ])
    return results


def missing_citation_note(query: str) -> str:
    """Warn when the user cites a document (number or year) that is not in the corpus."""
    catalogue = _catalogue()
    known = {d["doc_number"].upper() for d in catalogue}
    unknown = [n for n in DOC_NUMBER_RE.findall(unicodedata.normalize("NFC", query)) if n.upper() not in known]
    if unknown:
        return (f"⚠️ CẢNH BÁO: Văn bản {', '.join(unknown)} không có trong cơ sở dữ liệu. "
                "Chỉ thông báo không tìm thấy văn bản này, KHÔNG suy đoán nội dung.")
    q = _norm(query)
    cited = re.search(r"luật\s[^\d?,.]{2,60}?\s(?:năm\s)?((?:19|20)\d\d)", q)
    if cited and "tại thời điểm" not in q and "tính đến" not in q:
        year = cited[1]
        if not any(d["issue_date"].endswith(year) for d in catalogue if d["doc_type"] == "Luật"):
            return (f"⚠️ CẢNH BÁO: Cơ sở dữ liệu không có luật ban hành năm {year}. "
                    "Nói rõ điều này với người dùng trước khi dùng văn bản khác.")
    return ""


def format_context(results: list[dict]) -> str:
    """Render retrieval results for the LLM; citations are taken from the SOURCE field."""
    blocks = []
    for index, item in enumerate(results, 1):
        meta = item["metadata"]
        clauses = meta.get("clause_numbers") or []
        source = f"[{meta['doc_type']} {meta['doc_number']}] > Điều {meta['article_number']}. {meta['article_title']}"
        if item["article_text"] == item["content"] and clauses:
            source += f" > Khoản {', '.join(clauses)}"
        lines = [
            f"--- RESULT {index} ---",
            f"TITLE: {meta['title']} | SCOPE: {meta.get('scope') or 'Toàn quốc'}"
            f" | ISSUE: {meta['issue_date'] or 'chưa rõ'} | EFFECTIVE: {meta['effective_date'] or 'chưa rõ'}"
            f" | SOURCE: {source} | STATUS: {meta['status']}",
            f"URL: {meta['link']}",
            f"CONTENT: {item['article_text']}",
        ]
        for change in item["amendments"]:
            where = f"khoản {change['clauses']} " if change["clauses"] else ""
            lines.append(
                f"SỬA ĐỔI: {change['action']} {where}Điều {meta['article_number']} "
                f"theo SOURCE: [{change['doc_number']}] > Điều {change['article']}"
                + (f" > Khoản {change['clause']}" if change["clause"] else "")
                + f" (hiệu lực {change['effective_date'] or 'chưa rõ'}):\n{change['content'][:AMENDMENT_CHARS]}"
            )
        if item["relations"]:
            lines.append("QUAN HỆ VĂN BẢN: " + "; ".join(item["relations"]))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
