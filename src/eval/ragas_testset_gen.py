"""
RAGAS Testset Generator — generates synthetic test cases from PostgreSQL raw documents
and Qdrant chunks with metadata.

RAGAS TestsetGenerator accepts List[langchain_core.documents.Document], so we convert
data from PostgreSQL (raw legal texts) and Qdrant (chunked vectors + metadata) into
that format.

Usage:
    from src.eval.ragas_testset_gen import generate_from_postgres
    from src.eval.ragas_testset_gen import generate_from_qdrant
    from src.eval.ragas_testset_gen import generate_from_hybrid

    # From PostgreSQL raw documents only
    testset = generate_from_postgres(testset_size=20)

    # From Qdrant chunks only
    testset = generate_from_qdrant(testset_size=20)

    # Hybrid: raw docs from Postgres + enriched with Qdrant metadata
    testset = generate_from_hybrid(testset_size=30)
"""

import logging
import os
from typing import Any, Optional

from langchain_core.documents import Document

from src.core.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)


def _get_generator_llm():
    """Create LLM for testset generation (GPT-4o-mini for cost efficiency)."""
    from ragas.llms import LangchainLLMWrapper
    from langchain_openai import ChatOpenAI
    return LangchainLLMWrapper(ChatOpenAI(model="gpt-4o-mini", api_key=OPENAI_API_KEY))


def _get_generator_embeddings():
    """Create embeddings for testset generation."""
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from langchain_openai import OpenAIEmbeddings
    return LangchainEmbeddingsWrapper(OpenAIEmbeddings(model="text-embedding-3-small", api_key=OPENAI_API_KEY))


def load_docs_from_postgres(limit: int = 100) -> list[Document]:
    """Load raw legal documents from PostgreSQL.

    Queries the documents table (or equivalent) to get full raw text.
    Each row becomes one Document with metadata (title, doc_number, issue_date).
    """
    from sqlalchemy import create_engine, text
    from src.core.config import DATABASE_URL

    engine = create_engine(DATABASE_URL)
    docs = []

    with engine.connect() as conn:
        # Adjust table/column names to match your schema
        rows = conn.execute(text("""
            SELECT id, title, content, doc_number, issue_date, issuing_authority
            FROM documents
            WHERE content IS NOT NULL AND length(content) > 200
            ORDER BY issue_date DESC
            LIMIT :limit
        """), {"limit": limit})

        for row in rows:
            doc = Document(
                page_content=row.content,
                metadata={
                    "id": str(row.id),
                    "title": row.title or "",
                    "doc_number": row.doc_number or "",
                    "issue_date": str(row.issue_date) if row.issue_date else "",
                    "issuing_authority": row.issuing_authority or "",
                    "source": "postgres",
                },
            )
            docs.append(doc)

    logger.info(f"Loaded {len(docs)} documents from PostgreSQL")
    return docs


def load_docs_from_qdrant(limit: int = 200) -> list[Document]:
    """Load chunked documents from Qdrant with metadata.

    Scrolls through Qdrant points and converts each chunk to a Document.
    Metadata includes title, breadcrumb, doc_number, etc.
    """
    from src.services.vector_store import QdrantStore

    store = QdrantStore()
    docs = []

    offset = None
    collected = 0
    while collected < limit:
        batch_size = min(100, limit - collected)
        points, offset = store.client.scroll(
            collection_name=store.collection_name,
            limit=batch_size,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        if not points:
            break

        for point in points:
            payload = getattr(point, "payload", {}) or {}
            content = str(payload.get("content", "")).strip()
            if len(content) < 50:
                continue

            doc = Document(
                page_content=content,
                metadata={
                    "id": str(point.id),
                    "title": payload.get("title", ""),
                    "doc_number": payload.get("doc_number", ""),
                    "issue_date": payload.get("issue_date", ""),
                    "breadcrumb": payload.get("metadata", {}).get("breadcrumb", ""),
                    "chunk_id": payload.get("chunk_id", ""),
                    "source": "qdrant",
                },
            )
            docs.append(doc)
            collected += 1

        if offset is None:
            break

    logger.info(f"Loaded {len(docs)} chunks from Qdrant")
    return docs


def generate_from_postgres(
    testset_size: int = 20,
    output_path: Optional[str] = None,
) -> list[dict]:
    """Generate synthetic test cases from PostgreSQL raw documents."""
    from ragas.testset import TestsetGenerator

    docs = load_docs_from_postgres(limit=testset_size * 3)
    if not docs:
        raise ValueError("No documents found in PostgreSQL")

    generator = TestsetGenerator(
        llm=_get_generator_llm(),
        embedding_model=_get_generator_embeddings(),
    )

    logger.info(f"Generating {testset_size} test cases from {len(docs)} PostgreSQL documents...")
    testset = generator.generate_with_langchain_docs(docs, testset_size=testset_size)
    df = testset.to_pandas()

    results = []
    for _, row in df.iterrows():
        results.append({
            "question": str(row.get("question", "")),
            "expected_answer": str(row.get("answer", "")),
            "reference_doc": str(row.get("metadata", {}).get("title", "")),
            "supporting_excerpt": "",
            "evolution_type": str(row.get("evolution_type", "")),
            "episode_done": str(row.get("episode_done", "")),
        })

    if output_path:
        import json
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(results)} test cases → {output_path}")

    return results


def generate_from_qdrant(
    testset_size: int = 20,
    output_path: Optional[str] = None,
) -> list[dict]:
    """Generate synthetic test cases from Qdrant chunks."""
    from ragas.testset import TestsetGenerator

    docs = load_docs_from_qdrant(limit=testset_size * 5)
    if not docs:
        raise ValueError("No chunks found in Qdrant")

    generator = TestsetGenerator(
        llm=_get_generator_llm(),
        embedding_model=_get_generator_embeddings(),
    )

    logger.info(f"Generating {testset_size} test cases from {len(docs)} Qdrant chunks...")
    testset = generator.generate_with_langchain_docs(docs, testset_size=testset_size)
    df = testset.to_pandas()

    results = []
    for _, row in df.iterrows():
        meta = row.get("metadata", {})
        results.append({
            "question": str(row.get("question", "")),
            "expected_answer": str(row.get("answer", "")),
            "reference_doc": str(meta.get("title", "")),
            "supporting_excerpt": "",
            "evolution_type": str(row.get("evolution_type", "")),
            "episode_done": str(row.get("episode_done", "")),
        })

    if output_path:
        import json
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(results)} test cases → {output_path}")

    return results


def generate_from_hybrid(
    testset_size: int = 30,
    output_path: Optional[str] = None,
) -> list[dict]:
    """Generate synthetic test cases from both PostgreSQL + Qdrant.

    Combines raw documents from Postgres with chunked data from Qdrant
    for richer context and more diverse question types.
    """
    from ragas.testset import TestsetGenerator

    pg_docs = load_docs_from_postgres(limit=testset_size)
    qdrant_docs = load_docs_from_qdrant(limit=testset_size * 2)

    # Combine: raw docs first, then chunks
    all_docs = pg_docs + qdrant_docs
    logger.info(f"Combined {len(pg_docs)} Postgres docs + {len(qdrant_docs)} Qdrant chunks = {len(all_docs)} total")

    if not all_docs:
        raise ValueError("No documents found in either source")

    generator = TestsetGenerator(
        llm=_get_generator_llm(),
        embedding_model=_get_generator_embeddings(),
    )

    logger.info(f"Generating {testset_size} test cases from hybrid sources...")
    testset = generator.generate_with_langchain_docs(all_docs, testset_size=testset_size)
    df = testset.to_pandas()

    results = []
    for _, row in df.iterrows():
        meta = row.get("metadata", {})
        results.append({
            "question": str(row.get("question", "")),
            "expected_answer": str(row.get("answer", "")),
            "reference_doc": str(meta.get("title", "")),
            "supporting_excerpt": "",
            "evolution_type": str(row.get("evolution_type", "")),
            "source": str(meta.get("source", "")),
            "episode_done": str(row.get("episode_done", "")),
        })

    if output_path:
        import json
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(results)} test cases → {output_path}")

    return results
