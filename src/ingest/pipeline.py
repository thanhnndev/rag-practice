"""Standard ingestion pipeline: corpus -> legal structure -> PostgreSQL + Qdrant (dense + BM25) + Neo4j graph.

    uv run python -m src.ingest.pipeline                  # about 1000 chunks
    uv run python -m src.ingest.pipeline --dry-run        # chunk and report only, no writes, no API calls
    uv run python -m src.ingest.pipeline --reset          # rebuild the Qdrant collection and graph

Re-running is safe: point ids are derived from the document id and chunk text.
"""
import argparse
import json
import sys
import uuid

from sqlalchemy import create_engine, text

from src.core.config import (
    DB_URL, NEO4J_DATABASE, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USERNAME, OPENAI_API_KEY, QDRANT_COLLECTION,
)
from src.ingest.crawl import CORPUS_DIR, EDGE_TYPES
from src.ingest.legal_parser import (
    DOC_RANK, chunk_article, date_int, effective_date_from_text, find_amendments, parse_articles,
)
from src.services.sparse import SPARSE_VECTOR_NAME, document_vector

EMBED_BATCH = 100
DOC_FIELDS = ["id", "title", "link", "doc_type", "doc_number", "issue_date", "effective_date",
              "expiry_date", "issuer", "scope", "status"]


def read_jsonl(name: str) -> list[dict]:
    path = CORPUS_DIR / f"{name}.jsonl"
    if not path.exists():
        sys.exit(f"Missing {path}. Run: uv run python -m src.ingest.crawl")
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def stable_id(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, ":".join(parts)))


def parse_document(doc: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (articles, chunks, amendment directives) for one document."""
    if not doc["effective_date"]:
        doc["effective_date"] = effective_date_from_text(doc["content_md"])
    label = f"[{doc['doc_type']} {doc['doc_number']}] {doc['title']}"
    meta = {key: doc[key] for key in DOC_FIELDS + ["field_list"]}
    meta.update(
        doc_rank=DOC_RANK.get(doc["doc_type"], 9),
        issue_date_int=date_int(doc["issue_date"]),
        effective_date_int=date_int(doc["effective_date"]),
        year=(date_int(doc["issue_date"]) or 0) // 10000 or None,
    )
    articles, chunks, amendments, seen = [], [], [], {}
    for article in parse_articles(doc["content_md"]):
        seen[article.number] = seen.get(article.number, 0) + 1
        key = article.number if seen[article.number] == 1 else f"{article.number}#{seen[article.number]}"
        article_id = stable_id(doc["id"], key)
        articles.append({
            "id": article_id, "doc_id": doc["id"], "doc_number": doc["doc_number"], "number": article.number,
            "title": article.title, "chapter": article.chapter, "section": article.section,
            "content": article.text,
            "clauses": [{"id": stable_id(article_id, c.number, str(i)), "number": c.number,
                         "points": c.points, "content": c.text} for i, c in enumerate(article.clauses)],
        })
        for part in chunk_article(article, label):
            chunks.append({
                "point_id": stable_id(doc["id"], part["content"]),
                "content": part["content"],
                "payload": {
                    **meta, "breadcrumb": part["breadcrumb"], "chunk_len": len(part["content"]),
                    "level": part["level"], "article_id": article_id, "article_number": article.number,
                    "article_title": article.title, "chapter": article.chapter, "section": article.section,
                    "clause_numbers": part["clauses"], "amended_by": [],
                },
            })
        amendments += [{**a, "source_doc_id": doc["id"], "source_number": doc["doc_number"],
                        "source_article_id": article_id, "source_effective_date": doc["effective_date"]}
                       for a in find_amendments(article, doc["title"], doc["doc_number"])]
    unique = list({c["point_id"]: c for c in chunks}.values())
    return articles, unique, amendments


def build_corpus(documents: list[dict], max_chunks: int, max_per_doc: int) -> dict:
    """Parse whole documents, in corpus order, until the chunk budget is used.

    Documents are never truncated: one that exceeds the per-document cap or the
    remaining budget is skipped.
    """
    corpus = {"documents": [], "articles": [], "chunks": [], "amendments": []}
    for doc in documents:
        articles, chunks, amendments = parse_document(doc)
        if not chunks or len(chunks) > max_per_doc or len(corpus["chunks"]) + len(chunks) > max_chunks:
            continue
        corpus["documents"].append(doc)
        corpus["articles"] += articles
        corpus["chunks"] += chunks
        corpus["amendments"] += amendments
    resolve_amendments(corpus)
    return corpus


def resolve_amendments(corpus: dict) -> None:
    """Link directives to ingested articles and annotate the amended chunks."""
    by_number = {d["doc_number"].upper(): d["id"] for d in corpus["documents"]}
    articles = {(a["doc_id"], a["number"]): a["id"] for a in corpus["articles"]}
    resolved = []
    for item in corpus["amendments"]:
        target_doc = by_number.get(item["target_number"].upper())
        if not target_doc or target_doc == item["source_doc_id"]:
            continue
        item["target_doc_id"] = target_doc
        item["target_article_id"] = articles.get((target_doc, item["target_article"]), "")
        resolved.append(item)
    corpus["amendments"] = resolved
    for chunk in corpus["chunks"]:
        payload = chunk["payload"]
        notes = []
        for item in resolved:
            if item["target_article_id"] != payload["article_id"]:
                continue
            clauses = [c.strip() for c in item["clauses"].replace(" và ", ",").split(",") if c.strip()]
            if clauses and payload["clause_numbers"] and not set(clauses) & set(payload["clause_numbers"]):
                continue
            where = (f"khoản {item['clauses']} " if item["clauses"] else "") + f"Điều {item['target_article']}"
            notes.append(f"{item['action']} {where} bởi Điều {item['source_article']} văn bản "
                         f"{item['source_number']} (hiệu lực {item['source_effective_date'] or 'chưa rõ'})")
        payload["amended_by"] = sorted(set(notes))


def load_postgres(corpus: dict, reset: bool) -> None:
    engine = create_engine(DB_URL)
    columns = DOC_FIELDS + ["field_list", "content_md"]
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != "id")
    article_columns = ["id", "doc_id", "doc_number", "number", "title", "chapter", "section", "content"]
    with engine.begin() as conn:
        if reset:
            conn.execute(text("DROP TABLE IF EXISTS legal_articles, vbpl_db"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS vbpl_db (
                id TEXT PRIMARY KEY, title TEXT, link TEXT, doc_type TEXT, doc_number TEXT,
                issue_date TEXT, effective_date TEXT, expiry_date TEXT, issuer TEXT, scope TEXT,
                status TEXT, field_list TEXT[], content_md TEXT, is_fetched BOOLEAN DEFAULT FALSE
            )"""))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS legal_articles (
                id TEXT PRIMARY KEY, doc_id TEXT REFERENCES vbpl_db(id) ON DELETE CASCADE,
                doc_number TEXT, number TEXT, title TEXT, chapter TEXT, section TEXT, content TEXT
            )"""))
        conn.execute(
            text(f"INSERT INTO vbpl_db ({', '.join(columns)}, is_fetched) "
                 f"VALUES ({', '.join(':' + c for c in columns)}, TRUE) "
                 f"ON CONFLICT (id) DO UPDATE SET {updates}, is_fetched = TRUE"),
            [{c: d[c] for c in columns} for d in corpus["documents"]],
        )
        conn.execute(
            text(f"INSERT INTO legal_articles ({', '.join(article_columns)}) "
                 f"VALUES ({', '.join(':' + c for c in article_columns)}) ON CONFLICT (id) DO NOTHING"),
            [{c: a[c] for c in article_columns} for a in corpus["articles"]],
        )
    engine.dispose()


def load_qdrant(chunks: list[dict], reset: bool) -> None:
    from qdrant_client import models

    from src.services.embedder import get_embedder
    from src.services.vector_store import QdrantStore

    embedder = get_embedder()
    store = QdrantStore(collection_name=QDRANT_COLLECTION)
    if reset and store.client.collection_exists(QDRANT_COLLECTION):
        store.client.delete_collection(QDRANT_COLLECTION)
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start:start + EMBED_BATCH]
        vectors = embedder.embed_batch([c["content"] for c in batch])
        if start == 0:
            store.ensure_collection(vector_size=len(vectors[0]))
            if not store._has_sparse(store.client.get_collection(QDRANT_COLLECTION)):
                sys.exit(f"Collection {QDRANT_COLLECTION} has no BM25 vectors. Re-run with --reset.")
        store.upsert_points([
            models.PointStruct(
                id=c["point_id"],
                vector={"": vector, SPARSE_VECTOR_NAME: document_vector(c["content"])},
                payload={"content": c["content"], **c["payload"]},
            )
            for c, vector in zip(batch, vectors)
        ])
        print(f"  Qdrant: {start + len(batch)}/{len(chunks)}", flush=True)
    for name, schema in (("doc_number", "keyword"), ("doc_type", "keyword"), ("status", "keyword"),
                         ("article_id", "keyword"), ("article_number", "keyword"),
                         ("issue_date_int", "integer"), ("effective_date_int", "integer")):
        store.client.create_payload_index(QDRANT_COLLECTION, field_name=name, field_schema=schema)


def load_neo4j(corpus: dict, stubs: list[dict], relationships: list[dict], reset: bool) -> int:
    """Build the legal knowledge graph:

    (Document)-[:HAS_ARTICLE]->(Article)-[:HAS_CLAUSE]->(Clause), (Chunk)-[:PART_OF]->(Document),
    (Chunk)-[:IN_ARTICLE]->(Article), (Article)-[:AMENDS_ARTICLE]->(Article),
    (Document)-[:BASED_ON|GUIDES|AMENDS|REPLACES|REVOKES|REFERENCES]->(Document)
    """
    from neo4j import GraphDatabase

    docs = [{**{k: d[k] for k in DOC_FIELDS}, "ingested": True} for d in corpus["documents"]]
    ingested = {d["id"] for d in docs}
    used = {r[end] for r in relationships for end in ("source", "target")
            if r["source"] in ingested or r["target"] in ingested}
    docs += [{**{k: d[k] for k in DOC_FIELDS}, "ingested": False}
             for d in stubs if d["id"] in used and d["id"] not in ingested]
    # Corpus documents that did not fit the chunk budget stay as stubs too.
    present = {d["id"] for d in docs}
    docs += [{**{k: d[k] for k in DOC_FIELDS}, "ingested": False}
             for d in read_jsonl("documents") if d["id"] in used and d["id"] not in present]
    ids = {d["id"] for d in docs}

    nodes = [{"id": c["point_id"], "content": c["content"], "doc_id": c["payload"]["id"],
              "doc_number": c["payload"]["doc_number"], "breadcrumb": c["payload"]["breadcrumb"],
              "article_id": c["payload"]["article_id"]} for c in corpus["chunks"]]
    articles = [{k: v for k, v in a.items() if k != "clauses"} for a in corpus["articles"]]
    clauses = [{**c, "article_id": a["id"]} for a in corpus["articles"] for c in a["clauses"]]
    amendments = [a for a in corpus["amendments"] if a["target_article_id"]]

    edges = 0
    with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD)) as driver:
        with driver.session(database=NEO4J_DATABASE) as session:
            def run(query: str, **params) -> None:
                session.run(query, **params).consume()

            if reset:
                run("MATCH (n) WHERE n:Document OR n:Chunk OR n:Article OR n:Clause DETACH DELETE n")
            for label in ("Document", "Chunk", "Article", "Clause"):
                run(f"CREATE CONSTRAINT {label.lower()}_uid IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
            run("CREATE INDEX document_number IF NOT EXISTS FOR (d:Document) ON (d.doc_number)")
            run("CREATE FULLTEXT INDEX chunkFulltext IF NOT EXISTS FOR (c:Chunk) ON EACH [c.content]")
            run("CREATE FULLTEXT INDEX docFulltext IF NOT EXISTS FOR (d:Document) ON EACH [d.title]")
            run("UNWIND $rows AS row MERGE (d:Document {id: row.id}) SET d += row", rows=docs)
            run("UNWIND $rows AS row MATCH (d:Document {id: row.doc_id}) "
                "MERGE (a:Article {id: row.id}) SET a += row MERGE (d)-[:HAS_ARTICLE]->(a)", rows=articles)
            run("UNWIND $rows AS row MATCH (a:Article {id: row.article_id}) "
                "MERGE (k:Clause {id: row.id}) SET k += row MERGE (a)-[:HAS_CLAUSE]->(k)", rows=clauses)
            run("UNWIND $rows AS row MATCH (d:Document {id: row.doc_id}), (a:Article {id: row.article_id}) "
                "MERGE (c:Chunk {id: row.id}) SET c += row "
                "MERGE (d)-[:CONTAINS]->(c) MERGE (c)-[:PART_OF]->(d) MERGE (c)-[:IN_ARTICLE]->(a)", rows=nodes)
            run("UNWIND $rows AS row MATCH (s:Article {id: row.source_article_id}), (t:Article {id: row.target_article_id}) "
                "MERGE (s)-[r:AMENDS_ARTICLE {action: row.action, clauses: row.clauses, points: row.points, "
                "source_clause: row.source_clause}]->(t) "
                "SET r.effective_date = row.source_effective_date", rows=amendments)
            for rel_type in EDGE_TYPES:
                rows = [r for r in relationships
                        if r["type"] == rel_type and r["source"] in ids and r["target"] in ids]
                run("UNWIND $rows AS row MATCH (a:Document {id: row.source}), (b:Document {id: row.target}) "
                    f"MERGE (a)-[:{rel_type}]->(b)", rows=rows)
                edges += len(rows)
    return edges


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-chunks", type=int, default=1100, help="total chunk budget (controls token cost)")
    parser.add_argument("--max-chunks-per-doc", type=int, default=300, help="skip very long documents")
    parser.add_argument("--reset", action="store_true", help="drop the tables, Qdrant collection and graph first")
    parser.add_argument("--graph-only", action="store_true", help="rebuild only the Neo4j graph (no embedding)")
    parser.add_argument("--dry-run", action="store_true", help="parse and report only")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    corpus = build_corpus(read_jsonl("documents"), args.max_chunks, args.max_chunks_per_doc)
    characters = sum(len(c["content"]) for c in corpus["chunks"])
    print(f"{len(corpus['documents'])} documents, {len(corpus['articles'])} articles, "
          f"{len(corpus['chunks'])} chunks, {len(corpus['amendments'])} article-level amendments, "
          f"{characters:,} characters (roughly {characters // 2:,} embedding tokens)")
    if args.dry_run:
        return
    if args.graph_only:
        edges = load_neo4j(corpus, read_jsonl("stubs"), read_jsonl("relationships"), reset=True)
        print(f"Graph rebuilt: {edges} document relationships, {len(corpus['amendments'])} article amendments.")
        return
    if not OPENAI_API_KEY:
        sys.exit("OPENAI_API_KEY is empty. Fill it in .env, then run again.")

    print("PostgreSQL ...", flush=True)
    load_postgres(corpus, args.reset)
    print("Qdrant ...", flush=True)
    load_qdrant(corpus["chunks"], args.reset)
    print("Neo4j relationships ...", flush=True)
    edges = load_neo4j(corpus, read_jsonl("stubs"), read_jsonl("relationships"), args.reset)
    print(f"Done: {len(corpus['documents'])} documents, {len(corpus['chunks'])} chunks, "
          f"{edges} document relationships, {len(corpus['amendments'])} article amendments.")


if __name__ == "__main__":
    main()
