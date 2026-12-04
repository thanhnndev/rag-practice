#!/usr/bin/env python3
"""
Initialize Neo4j Graph Schema for Performance-Optimized Legal GraphRAG
"""
import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
NEO4J_USER = os.getenv("NEO4J_USERNAME", os.getenv("NEO4J_USER", "neo4j"))
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

class GraphSchemaInitializer:
    def __init__(self):
        self.driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    def close(self):
        self.driver.close()
    
    def init_schema(self):
        """Initialize the optimized graph schema with performance-focused indexes"""
        with self.driver.session() as session:
            # Create node constraints and indexes for performance
            print("Creating Node Constraints and Indexes...")
            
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
            
            print("✓ Node constraints and indexes created")
            
            # Create full-text search indexes for content search
            try:
                session.run("CREATE FULLTEXT INDEX chunkFulltext FOR (c:Chunk) ON EACH [c.content]")
                session.run("CREATE FULLTEXT INDEX docFulltext FOR (d:Document) ON EACH [d.title, d.content_text]")
                print("✓ Full-text search indexes created")
            except Exception as e:
                print(f"⚠ Full-text index creation failed (might require Neo4j Enterprise): {e}")
    
    def test_connection(self):
        """Test the connection to Neo4j"""
        try:
            with self.driver.session() as session:
                result = session.run("RETURN 'Connection successful' AS message")
                record = result.single()
                print(f"✓ {record['message']}")
                return True
        except Exception as e:
            print(f"✗ Connection failed: {e}")
            return False

def main():
    print("🚀 Initializing Neo4j Graph Schema for Legal GraphRAG...")
    
    initializer = GraphSchemaInitializer()
    
    # Test connection first
    if not initializer.test_connection():
        print("❌ Cannot connect to Neo4j. Please check your configuration.")
        return
    
    # Initialize schema
    initializer.init_schema()
    
    # Close connection
    initializer.close()
    
    print("\n✅ Graph schema initialization complete!")
    print("Next steps:")
    print("1. Run data migration script to populate the graph")
    print("2. Configure the GraphRAG retriever to use the new schema")
    print("3. Test the performance improvements")

if __name__ == "__main__":
    main()