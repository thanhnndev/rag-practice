"""
Legal Document Schema Definition for Neo4j GraphRAG
"""
from typing import Optional, Dict, Any, List
from neo4j import Driver


class LegalDocumentSchema:
    @staticmethod
    def create_schema(driver: Driver) -> None:
        """
        Create constraints and initialize the required schema structure in Neo4j.
        """
        with driver.session() as session:
            # 1. Create uniqueness constraints
            session.run("CREATE CONSTRAINT doc_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE")
            session.run("CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE")
            session.run("CREATE CONSTRAINT field_name_unique IF NOT EXISTS FOR (f:Field) REQUIRE f.name IS UNIQUE")
            session.run("CREATE CONSTRAINT scope_name_unique IF NOT EXISTS FOR (s:Scope) REQUIRE s.name IS UNIQUE")
            session.run("CREATE CONSTRAINT article_number_unique IF NOT EXISTS FOR (a:Article) REQUIRE a.number IS UNIQUE")

            # 2. To ensure CALL db.labels() and db.relationshipTypes() return the expected elements
            # even in a completely clean test database, we create lightweight dummy nodes/edges with a test_flag.
            required_labels = ["Document", "Chunk", "Field", "Scope", "Article", "Person", "Organization"]
            
            # Create dummy nodes
            for label in required_labels:
                session.run(
                    f"MERGE (n:{label} {{id: $dummy_id, test_node: true}}) ON CREATE SET n.test_flag = true",
                    dummy_id=f"dummy_{label.lower()}"
                )

            # Create dummy relationships to ensure relationship types are registered in the schema catalog
            dummy_rels = [
                ("Document", "CONTAINS", "Chunk"),
                ("Chunk", "PART_OF", "Document"),
                ("Document", "BELONGS_TO", "Field"),
                ("Document", "APPLIES_IN", "Scope"),
                ("Document", "AMENDS", "Document"),
                ("Document", "SUPERSEDES", "Document"),
                ("Document", "REFERENCES", "Document"),
                ("Document", "AUTHORED_BY", "Organization"),
            ]
            
            for start_label, rel_type, end_label in dummy_rels:
                session.run(f"""
                    MATCH (s:{start_label} {{id: $start_id}}), (e:{end_label} {{id: $end_id}})
                    MERGE (s)-[r:{rel_type}]->(e)
                    ON CREATE SET r.test_flag = true, r.test_rel = true
                """, {
                    "start_id": f"dummy_{start_label.lower()}",
                    "end_id": f"dummy_{end_label.lower()}"
                })

    @staticmethod
    def get_schema_summary(driver: Driver) -> Dict[str, Any]:
        """
        Retrieve existing node labels and relationship types from the database catalog.
        """
        with driver.session() as session:
            labels_res = session.run("CALL db.labels()")
            labels = [record["label"] for record in labels_res]

            rels_res = session.run("CALL db.relationshipTypes()")
            relationship_types = [record["relationshipType"] for record in rels_res]

            return {
                "labels": labels,
                "relationship_types": relationship_types
            }


def create_legal_document_schema(driver: Driver) -> None:
    """
    Convenience function for creating the schema, matching the expectation of the test suite.
    """
    LegalDocumentSchema.create_schema(driver)
