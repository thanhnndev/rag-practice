"""
Neo4j Index and Constraint Creation Module

This module provides functions to create and manage database indexes and 
constraints specifically optimized for legal document queries.
"""
from typing import Optional
from neo4j import Driver
from src.neo4j.neo4j_connection import get_neo4j_driver
from src.models.legal_document_schema import LegalDocumentSchema


def create_indexes(driver: Optional[Driver] = None) -> None:
    """
    Create performance-optimized indexes for legal document queries.
    """
    if driver is None:
        driver = get_neo4j_driver()
    
    with driver.session() as session:
        print("Creating performance indexes...")
        
        # Document indexes
        session.run("CREATE INDEX doc_id IF NOT EXISTS FOR (d:Document) ON (d.id)")
        session.run("CREATE INDEX doc_status IF NOT EXISTS FOR (d:Document) ON (d.status)")
        session.run("CREATE INDEX doc_effective_date IF NOT EXISTS FOR (d:Document) ON (d.effective_date)")
        session.run("CREATE INDEX doc_issue_date IF NOT EXISTS FOR (d:Document) ON (d.issue_date)")
        session.run("CREATE INDEX doc_type IF NOT EXISTS FOR (d:Document) ON (d.doc_type)")
        session.run("CREATE INDEX doc_title IF NOT EXISTS FOR (d:Document) ON (d.title)")
        
        # Composite indexes for common filters
        session.run("CREATE INDEX doc_status_date IF NOT EXISTS FOR (d:Document) ON (d.status, d.effective_date)")
        session.run("CREATE INDEX doc_type_status IF NOT EXISTS FOR (d:Document) ON (d.doc_type, d.status)")
        
        # Chunk indexes
        session.run("CREATE INDEX chunk_id IF NOT EXISTS FOR (c:Chunk) ON (c.id)")
        session.run("CREATE TEXT INDEX chunk_content IF NOT EXISTS FOR (c:Chunk) ON (c.content)")
        
        # Field and Scope indexes
        session.run("CREATE INDEX field_name IF NOT EXISTS FOR (f:Field) ON (f.name)")
        session.run("CREATE INDEX scope_name IF NOT EXISTS FOR (s:Scope) ON (s.name)")
        
        # Article indexes
        session.run("CREATE INDEX article_number IF NOT EXISTS FOR (a:Article) ON (a.number)")
        session.run("CREATE INDEX article_title IF NOT EXISTS FOR (a:Article) ON (a.title)")
        
        # Person and Organization indexes
        session.run("CREATE INDEX person_name IF NOT EXISTS FOR (p:Person) ON (p.name)")
        session.run("CREATE INDEX org_name IF NOT EXISTS FOR (o:Organization) ON (o.name)")
        
        print("✓ Performance indexes created")


def create_constraints(driver: Optional[Driver] = None) -> None:
    """
    Create uniqueness constraints for legal document schema.
    """
    if driver is None:
        driver = get_neo4j_driver()
    
    with driver.session() as session:
        print("Creating uniqueness constraints...")
        
        # Document ID constraint
        session.run("CREATE CONSTRAINT doc_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE")
        
        # Chunk ID constraint
        session.run("CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE")
        
        # Field name constraint
        session.run("CREATE CONSTRAINT field_name_unique IF NOT EXISTS FOR (f:Field) REQUIRE f.name IS UNIQUE")
        
        # Scope name constraint
        session.run("CREATE CONSTRAINT scope_name_unique IF NOT EXISTS FOR (s:Scope) REQUIRE s.name IS UNIQUE")
        
        # Article number constraint
        session.run("CREATE CONSTRAINT article_number_unique IF NOT EXISTS FOR (a:Article) REQUIRE a.number IS UNIQUE")
        
        print("✓ Uniqueness constraints created")


def create_fulltext_indexes(driver: Optional[Driver] = None) -> None:
    """
    Create full-text search indexes for content-based queries.
    These require Neo4j Fulltext Indexes plugin or Enterprise Edition.
    """
    if driver is None:
        driver = get_neo4j_driver()
    
    with driver.session() as session:
        print("Creating full-text search indexes...")
        
        try:
            # Create full-text indexes for content search
            session.run("CREATE FULLTEXT INDEX chunkFulltext IF NOT EXISTS FOR (c:Chunk) ON EACH [c.content]")
            session.run("CREATE FULLTEXT INDEX docFulltext IF NOT EXISTS FOR (d:Document) ON EACH [d.title, d.content_text]")
            print("✓ Full-text search indexes created")
        except Exception as e:
            print(f"⚠ Full-text index creation failed (requires Neo4j Enterprise): {e}")


def create_temporal_indexes(driver: Optional[Driver] = None) -> None:
    """
    Create indexes optimized for temporal reasoning queries.
    """
    if driver is None:
        driver = get_neo4j_driver()
    
    with driver.session() as session:
        print("Creating temporal reasoning indexes...")
        
        # Indexes for temporal queries
        session.run("CREATE INDEX doc_temporal_index IF NOT EXISTS FOR (d:Document) ON (d.issue_date, d.effective_date, d.status)")
        
        print("✓ Temporal reasoning indexes created")


def create_all_indexes_and_constraints(driver: Optional[Driver] = None) -> None:
    """
    Create all indexes and constraints for the legal document schema.
    """
    print("Creating all indexes and constraints...")
    
    # Use the LegalDocumentSchema class methods for consistency
    LegalDocumentSchema.create_schema(driver)
    
    # Additional specialized indexes
    create_fulltext_indexes(driver)
    create_temporal_indexes(driver)
    
    print("✓ All indexes and constraints created successfully")


def validate_indexes(driver: Optional[Driver] = None) -> dict:
    """
    Validate that all required indexes and constraints exist.
    """
    if driver is None:
        driver = get_neo4j_driver()
    
    with driver.session() as session:
        # Get existing indexes
        indexes_result = session.run("SHOW INDEXES")
        existing_indexes = [record["name"] for record in indexes_result]
        
        # Get existing constraints
        constraints_result = session.run("SHOW CONSTRAINTS")
        existing_constraints = [record["name"] for record in constraints_result]
        
        # Define expected indexes and constraints
        expected_indexes = [
            "doc_id", "doc_status", "doc_effective_date", "doc_issue_date", 
            "doc_type", "doc_title", "doc_status_date", "doc_type_status",
            "chunk_id", "chunk_content", "field_name", "scope_name", 
            "article_number", "article_title", "person_name", "org_name"
        ]
        
        expected_constraints = [
            "doc_id_unique", "chunk_id_unique", "field_name_unique", 
            "scope_name_unique", "article_number_unique"
        ]
        
        # Check for missing indexes and constraints
        missing_indexes = [idx for idx in expected_indexes if not any(idx.replace('_', '') in ex for ex in existing_indexes)]
        missing_constraints = [con for con in expected_constraints if not any(con.replace('_', '') in ex for ex in existing_constraints)]
        
        return {
            "indexes": {
                "existing": existing_indexes,
                "expected": expected_indexes,
                "missing": missing_indexes
            },
            "constraints": {
                "existing": existing_constraints,
                "expected": expected_constraints,
                "missing": missing_constraints
            }
        }