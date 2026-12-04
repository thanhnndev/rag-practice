"""Standard ingestion pipeline: corpus -> chunks -> PostgreSQL + Qdrant (dense + BM25) + Neo4j.

    uv run python -m src.ingest.pipeline                  # about 1000 chunks
    uv run python -m src.ingest.pipeline --dry-run        # chunk and report only, no writes, no API calls
    uv run python -m src.ingest.pipeline --reset          # rebuild the Qdrant collection and graph

Re-running is safe: point ids are derived from the document id and chunk text.
"""
import argparse
import json
import re
import sys
import uuid

from sqlalchemy import create_engine, text

from src.core.config import (
    DB_URL, NEO4J_DATABASE, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USERNAME, OPENAI_API_KEY, QDRANT_COLLECTION,
)
from src.ingest.crawl import CORPUS_DIR, RELATION_TYPES
from src.ingest.md_chunker import MarkdownLegalChunker
from src.services.sparse import SPARSE_VECTOR_NAME, document_vector

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
EMBED_BATCH = 100
DOC_FIELDS = ["id", "title", "link", "doc_type", "doc_number", "issue_date", "effective_date", "scope", "status"]


def read_jsonl(name: str) -> list[dict]:
    path = CORPUS_DIR / f"{name}.jsonl"
    if not path.exists():
        sys.exit(f"Missing {path}. Run: uv run python -m src.ingest.crawl")
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def build_chunks(documents: list[dict], max_chunks: int, max_per_doc: int) -> tuple[list[dict], list[dict]]:
    """Chunk whole documents, in corpus order, until the chunk budget is used.

    Documents are never truncated: one that exceeds the per-document cap or the
    remaining budget is skipped.
    """
    chunker = MarkdownLegalChunker(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    selected, chunks = [], []
    for doc in documents:
        meta = {key: doc[key] for key in DOC_FIELDS + ["field_list"]}
        seen, own = set(), []
        for chunk in chunker.chunk_document(meta, doc["content_md"]):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc['id']}:{chunk['content']}"))
            if point_id not in seen:
                seen.add(point_id)
                own.append({"point_id": point_id, "content": chunk["content"], "payload": chunk["metadata"]})
        if not own or len(own) > max_per_doc or len(chunks) + len(own) > max_chunks:
            continue
        selected.append(doc)
        chunks.extend(own)
    return selected, chunks


def load_postgres(documents: list[dict]) -> None:
    engine = create_engine(DB_URL)
    columns = DOC_FIELDS + ["field_list", "content_md"]
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != "id")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS vbpl_db (
                id INTEGER PRIMARY KEY, title TEXT, link TEXT, doc_type TEXT, doc_number TEXT,
                issue_date TEXT, effective_date TEXT, scope TEXT, status TEXT,
                field_list TEXT[], content_md TEXT, is_fetched BOOLEAN DEFAULT FALSE
            )"""))
        conn.execute(
            text(f"INSERT INTO vbpl_db ({', '.join(columns)}, is_fetched) "
                 f"VALUES ({', '.join(':' + c for c in columns)}, TRUE) "
                 f"ON CONFLICT (id) DO UPDATE SET {updates}, is_fetched = TRUE"),
            [{c: d[c] for c in columns} for d in documents],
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
        print(f"  Qdrant: {start + len(batch)}/{len(chunks)}")


def load_neo4j(documents: list[dict], chunks: list[dict], relationships: list[dict], reset: bool) -> int:
    from neo4j import GraphDatabase

    docs = [{**{k: d[k] for k in DOC_FIELDS}, "id": str(d["id"])} for d in documents]
    ids = {d["id"] for d in docs}
    nodes, articles = [], []
    for c in chunks:
        meta = c["payload"]
        node = {"id": c["point_id"], "content": c["content"], "doc_id": str(meta["id"]),
                "doc_number": meta["doc_number"], "breadcrumb": meta["breadcrumb"]}
        nodes.append(node)
        found = re.search(r"> Điều (\d+)", meta["breadcrumb"])
        if found:
            articles.append({"number": found.group(1), "doc_id": node["doc_id"], "chunk_id": node["id"]})

    edges = 0
    with GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD)) as driver:
        with driver.session(database=NEO4J_DATABASE) as session:
            if reset:
                session.run("MATCH (n) WHERE n:Document OR n:Chunk OR n:Article DETACH DELETE n").consume()
            for statement in (
                "CREATE CONSTRAINT document_id IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE",
                "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE",
                "CREATE INDEX article_key IF NOT EXISTS FOR (a:Article) ON (a.doc_id, a.number)",
                "CREATE FULLTEXT INDEX chunkFulltext IF NOT EXISTS FOR (c:Chunk) ON EACH [c.content]",
                "CREATE FULLTEXT INDEX docFulltext IF NOT EXISTS FOR (d:Document) ON EACH [d.title]",
            ):
                session.run(statement).consume()
            session.run("UNWIND $rows AS row MERGE (d:Document {id: row.id}) SET d += row", rows=docs).consume()
            session.run(
                "UNWIND $rows AS row MERGE (c:Chunk {id: row.id}) SET c += row "
                "WITH c, row MATCH (d:Document {id: row.doc_id}) MERGE (d)-[:CONTAINS]->(c) MERGE (c)-[:PART_OF]->(d)",
                rows=nodes,
            ).consume()
            session.run(
                "UNWIND $rows AS row MATCH (d:Document {id: row.doc_id}), (c:Chunk {id: row.chunk_id}) "
                "MERGE (a:Article {doc_id: row.doc_id, number: row.number}) "
                "MERGE (d)-[:HAS_ARTICLE]->(a) MERGE (c)-[:PART_OF]->(a)",
                rows=articles,
            ).consume()
            for rel_type in set(RELATION_TYPES.values()):
                rows = [
                    {"source": str(r["source"]), "target": str(r["target"])}
                    for r in relationships
                    if r["type"] == rel_type and str(r["source"]) in ids and str(r["target"]) in ids
                ]
                session.run(
                    "UNWIND $rows AS row MATCH (a:Document {id: row.source}), (b:Document {id: row.target}) "
                    f"MERGE (a)-[:{rel_type}]->(b)",
                    rows=rows,
                ).consume()
                edges += len(rows)
    return edges


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-chunks", type=int, default=1000, help="total chunk budget (controls token cost)")
    parser.add_argument("--max-chunks-per-doc", type=int, default=120, help="skip very long documents")
    parser.add_argument("--reset", action="store_true", help="drop the Qdrant collection and graph first")
    parser.add_argument("--dry-run", action="store_true", help="chunk and report only")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    documents, chunks = build_chunks(read_jsonl("documents"), args.max_chunks, args.max_chunks_per_doc)
    relationships = read_jsonl("relationships")
    characters = sum(len(c["content"]) for c in chunks)
    print(f"{len(documents)} documents -> {len(chunks)} chunks, {characters:,} characters "
          f"(roughly {characters // 2:,} embedding tokens)")
    if args.dry_run:
        return
    if not OPENAI_API_KEY:
        sys.exit("OPENAI_API_KEY is empty. Fill it in .env, then run again.")

    print("PostgreSQL ...")
    load_postgres(documents)
    print("Qdrant ...")
    load_qdrant(chunks, args.reset)
    print("Neo4j ...")
    edges = load_neo4j(documents, chunks, relationships, args.reset)
    print(f"Done: {len(documents)} documents, {len(chunks)} chunks, {edges} document relationships.")


if __name__ == "__main__":
    main()
