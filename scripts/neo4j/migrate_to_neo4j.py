#!/usr/bin/env python3
"""
Performance-Optimized Migration from PostgreSQL to Neo4j for Legal GraphRAG
"""
import os
import time
import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any
import uuid
import re
from tqdm import tqdm
import sys
# Dynamically add project root and src directory to python path for robust importing
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src_path = os.path.join(project_root, "src")
for p in (src_path, project_root):
    if p not in sys.path:
        sys.path.insert(0, p)

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from neo4j import GraphDatabase

try:
    from src.ingest.md_chunker import MarkdownLegalChunker
except ModuleNotFoundError:
    try:
        from ingest.md_chunker import MarkdownLegalChunker
    except ModuleNotFoundError:
        sys.path.insert(0, os.path.join(project_root, "src"))
        from ingest.md_chunker import MarkdownLegalChunker

load_dotenv()

# Database configurations
def get_db_url():
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    
    db_user = os.getenv("POSTGRES_USER", "")
    db_pwd = os.getenv("POSTGRES_PASSWORD", "")
    db_host = os.getenv("POSTGRES_HOST", "localhost")
    db_port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "vbpl_db")
    
    return f"postgresql://{db_user}:{db_pwd}@{db_host}:{db_port}/{db_name}"

DB_URL = get_db_url()
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
NEO4J_USER = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

class OptimizedMigrationPipeline:
    def __init__(self, batch_size=1000, max_workers=4):
        self.batch_size = batch_size
        self.max_workers = max_workers
        self.pg_engine = create_engine(DB_URL)
        self.neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        self.chunker = MarkdownLegalChunker()
        
    def close(self):
        self.neo4j_driver.close()
    
    def extract_documents(self, limit=None, doc_number=None) -> List[Dict[str, Any]]:
        """Extract documents from PostgreSQL with optimized query"""
        print("📦 Extracting documents from PostgreSQL...")
        
        query = """
            SELECT id, title, link, doc_type, doc_number, issue_date, effective_date, 
                   scope, status, content_md, field_list
            FROM vbpl_db 
            WHERE is_fetched = TRUE
        """
        
        params = {}
        if doc_number:
            query += " AND doc_number = :doc_number"
            params["doc_number"] = doc_number
            
        query += " ORDER BY id"
        
        if limit:
            query += " LIMIT :limit"
            params["limit"] = limit
            
        with self.pg_engine.connect() as conn:
            result = conn.execute(text(query), params)
            columns = result.keys()
            docs = [dict(zip(columns, row)) for row in result.fetchall()]
        
        print(f"✓ Extracted {len(docs)} documents")
        return docs
    def extract_chunks_from_content(self, doc_id: str, content: str, title: str, doc_number: str, doc_dict: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract chunks using the same MarkdownChunker as Qdrant for perfect alignment"""
        # Call MarkdownChunker to generate identical chunks
        raw_chunks = self.chunker.chunk_document(doc_dict, content)
        
        chunks = []
        for chunk in raw_chunks:
            text_content = chunk["content"]
            
            # Deterministic ID exactly matching main_ingest.py
            m = hashlib.md5()
            m.update(text_content.encode('utf-8'))
            deterministic_id = str(uuid.UUID(m.hexdigest()))
            
            chunks.append({
                "id": deterministic_id,
                "content": text_content,
                "doc_id": doc_id,
                "doc_number": doc_number
            })
            
        return chunks

    def extract_articles_from_chunk(self, chunk_id: str, content: str, doc_id: str, doc_number: str) -> List[Dict[str, Any]]:
        """Extract Articles and relationships from chunk content in Python"""
        pattern = r'(?i)(?:^|\n)\s*Điều\s+(\d+)[:\.\s]+([^\n]+)'
        matches = re.findall(pattern, content)
        articles = []
        for match in matches:
            article_num = match[0].strip()
            article_title = match[1].strip()
            if article_num:
                articles.append({
                    "number": article_num,
                    "title": article_title,
                    "chunk_id": chunk_id,
                    "doc_id": doc_id,
                    "doc_number": doc_number
                })
        return articles
    
    def enrich_documents(self, docs: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Enrich documents with extracted chunks, articles and relationships"""
        print("🔄 Enriching documents with chunks and relationships...")
        
        all_enriched_docs = []
        all_chunks = []
        all_articles = []
        
        for doc in tqdm(docs, desc="Processing documents", unit="doc"):
            doc_id = str(doc['id'])
            content = doc.get('content_md', '') or ''
            title = doc.get('title', '')
            doc_number = doc.get('doc_number', '') or ''
            
            # Extract chunks from content using unified chunker
            chunks = self.extract_chunks_from_content(doc_id, content, title, doc_number, doc)
            
            # Extract articles from chunks
            for chunk in chunks:
                articles = self.extract_articles_from_chunk(chunk["id"], chunk["content"], doc_id, doc_number)
                all_articles.extend(articles)
            
            # Add document with enriched info
            enriched_doc = {
                **doc,
                "id": doc_id,
                "chunks": [c["id"] for c in chunks],
                "num_chunks": len(chunks)
            }
            all_enriched_docs.append(enriched_doc)
            all_chunks.extend(chunks)
        
        print(f"✓ Enriched {len(all_enriched_docs)} documents with {len(all_chunks)} chunks, {len(all_articles)} articles")
        return all_enriched_docs, all_chunks, all_articles
    
    def create_nodes_in_batches(self, docs: List[Dict[str, Any]], chunks: List[Dict[str, Any]], articles: List[Dict[str, Any]]):
        """Create nodes in Neo4j using batch operations for performance"""
        print("💾 Creating nodes in Neo4j...")
        
        # Create documents in batches
        total_docs = len(docs)
        for i in tqdm(range(0, total_docs, self.batch_size), desc="Creating documents", unit="batch"):
            batch = docs[i:i+self.batch_size]
            self._create_document_batch(batch)
        
        # Create chunks in batches
        total_chunks = len(chunks)
        for i in tqdm(range(0, total_chunks, self.batch_size), desc="Creating chunks", unit="batch"):
            batch = chunks[i:i+self.batch_size]
            self._create_chunk_batch(batch)

        # Create articles in batches
        total_articles = len(articles)
        for i in tqdm(range(0, total_articles, self.batch_size), desc="Creating articles", unit="batch"):
            batch = articles[i:i+self.batch_size]
            self._create_article_batch(batch)
        
        print("✓ Created nodes in Neo4j")
    
    def _create_document_batch(self, docs: List[Dict[str, Any]]):
        """Create a batch of documents"""
        with self.neo4j_driver.session() as session:
            session.run("""
                UNWIND $docs AS doc
                MERGE (d:Document {id: doc.id})
                SET d += {
                    title: doc.title,
                    link: doc.link,
                    doc_type: doc.doc_type,
                    doc_number: doc.doc_number,
                    issue_date: doc.issue_date,
                    effective_date: doc.effective_date,
                    scope: doc.scope,
                    status: doc.status,
                    num_chunks: doc.num_chunks,
                    created_at: toString(datetime())
                }
            """, docs=docs)
    
    def _create_chunk_batch(self, chunks: List[Dict[str, Any]]):
        """Create a batch of chunks and their relationships to documents"""
        with self.neo4j_driver.session() as session:
            session.run("""
                UNWIND $chunks AS chunk
                MERGE (c:Chunk {id: chunk.id})
                SET c += {
                    content: chunk.content,
                    doc_id: chunk.doc_id,
                    doc_number: chunk.doc_number,
                    created_at: toString(datetime())
                }
                WITH chunk, c
                MATCH (d:Document {id: chunk.doc_id})
                MERGE (d)-[:CONTAINS]->(c)
                MERGE (c)-[:PART_OF]->(d)
            """, chunks=chunks)

    def _create_article_batch(self, articles: List[Dict[str, Any]]):
        """Create a batch of articles and their relationships to documents and chunks"""
        with self.neo4j_driver.session() as session:
            session.run("""
                UNWIND $articles AS art
                MERGE (a:Article {number: art.number, doc_id: art.doc_id})
                SET a += {
                    title: art.title,
                    doc_number: art.doc_number,
                    created_at: toString(datetime())
                }
                WITH art, a
                MATCH (d:Document {id: art.doc_id})
                MERGE (d)-[:HAS_ARTICLE]->(a)
                WITH art, a
                MATCH (c:Chunk {id: art.chunk_id})
                MERGE (c)-[:PART_OF]->(a)
            """, articles=articles)
    
    def create_indexes_and_constraints(self):
        """Create additional indexes for better query performance"""
        print(".CreateIndexes and constraints...")
        
        with self.neo4j_driver.session() as session:
            try:
                session.run("CREATE CONSTRAINT UNIQUE_DOCUMENT_ID FOR (d:Document) REQUIRE d.id IS UNIQUE")
            except Exception:
                pass
            try:
                session.run("CREATE CONSTRAINT UNIQUE_CHUNK_ID FOR (c:Chunk) REQUIRE c.id IS UNIQUE")
            except Exception:
                pass
            try:
                session.run(
                    "CREATE FULLTEXT INDEX chunkFulltext IF NOT EXISTS "
                    "FOR (c:Chunk) ON EACH [c.content]"
                )
            except Exception as e:
                print(f"⚠️ Warning: Could not create fulltext index: {e}")
            print("✓ Ensured constraints and indexes")
    
    def run(self, limit=None, doc_number=None):
        """Run the complete migration pipeline"""
        start_time = time.time()
        
        print("🚀 Starting Performance-Optimized Migration to Neo4j...")
        
        # Clear existing Neo4j database for a clean start if this is a full migration
        if not doc_number:
            print("🗑️ Clearing existing nodes and relationships in Neo4j to ensure a clean slate...")
            with self.neo4j_driver.session() as session:
                session.run("MATCH (n) DETACH DELETE n")
            print("✅ Neo4j database cleared.")
        else:
            print(f"🗑️ Clearing existing data for document '{doc_number}' only (incremental mode)...")
            with self.neo4j_driver.session() as session:
                session.run(
                    "MATCH (d:Document {doc_number: $doc_number}) "
                    "DETACH DELETE d",
                    doc_number=doc_number,
                )
                session.run(
                    "MATCH (c:Chunk {doc_number: $doc_number}) "
                    "DETACH DELETE c",
                    doc_number=doc_number,
                )
                session.run(
                    "MATCH (a:Article {doc_number: $doc_number}) "
                    "DETACH DELETE a",
                    doc_number=doc_number,
                )
            print(f"✅ Cleared existing data for document '{doc_number}'.")
            
        # 1. Extract documents from PostgreSQL
        docs = self.extract_documents(limit, doc_number)
        if not docs:
            print("⚠ No documents found to migrate")
            return
        
        # 2. Enrich documents with chunks & articles
        enriched_docs, chunks, articles = self.enrich_documents(docs)
        
        # 3. Create nodes in Neo4j
        self.create_nodes_in_batches(enriched_docs, chunks, articles)
        
        # 4. Create additional indexes and relationships
        self.create_indexes_and_constraints()
        
        # 5. Extract document-to-document relationships (Phase 1-4)
        print("\n🔗 [Step 5/5] Extracting document relationships (REPLACES, AMENDS, GUIDES, BASED_ON)...")
        try:
            from scripts.extract_doc_relationships import RelationshipExtractor
            extractor = RelationshipExtractor()
            try:
                extractor.run()
            finally:
                extractor.close()
            print("✓ Successfully extracted document relationships")
        except Exception as e:
            print(f"⚠️ Warning: Could not complete relationship extraction: {e}")
        
        total_time = time.time() - start_time
        print(f"\n✅ Full Graph Migration & Extraction complete!")
        print(f"📊 Stats: {len(docs)} documents, {len(chunks)} chunks, {len(articles)} articles in {total_time:.2f}s")
        print(f"⚡ Performance: {len(docs)/total_time:.2f} docs/sec")
 
 
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Performance-Optimized Migration from PostgreSQL to Neo4j for Legal GraphRAG")
    parser.add_argument("--limit", type=int, default=None, help="Limit the number of documents to migrate")
    parser.add_argument("--doc-number", type=str, default=None, help="Filter to migrate only a specific document by its symbol number (Số ký hiệu)")
    
    args = parser.parse_args()
    
    if args.limit:
        print(f"🎯 Limiting migration to {args.limit} documents")
    if args.doc_number:
        print(f"🎯 Filtering migration to document number: {args.doc_number}")
        
    # Run migration
    migration_pipeline = OptimizedMigrationPipeline(batch_size=1000)
    migration_pipeline.run(limit=args.limit, doc_number=args.doc_number)
    migration_pipeline.close()

if __name__ == "__main__":
    main()