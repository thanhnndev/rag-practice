"""
Schema Validation Tests

Comprehensive tests to validate the legal document schema implementation.
Tests include node labels, relationship types, constraints, and index validation.
"""
import pytest
from neo4j import Driver
from src.neo4j.neo4j_connection import get_neo4j_driver, test_async_connection
from src.models.legal_document_schema import LegalDocumentSchema, create_legal_document_schema
from src.neo4j.neo4j_indexes import validate_indexes, create_all_indexes_and_constraints


@pytest.fixture(scope="module")
def neo4j_driver():
    """
    Fixture to provide Neo4j driver for tests
    """
    driver = get_neo4j_driver()

    # Clean up any existing test data
    with driver.session() as session:
        session.run("MATCH (n) WHERE n:test_node DELETE n")
        session.run("MATCH ()-[r]->() WHERE r:test_rel DELETE r")

    yield driver


def test_neo4j_connection(neo4j_driver: Driver):
    """
    Test that Neo4j connection is working properly
    """
    with neo4j_driver.session() as session:
        result = session.run("RETURN 'Connection OK' AS message")
        record = result.single()
        assert record["message"] == "Connection OK"


def test_create_schema(neo4j_driver: Driver):
    """
    Test that the legal document schema can be created successfully
    """
    try:
        create_legal_document_schema(neo4j_driver)
        assert True  # If we get here without exception, creation was successful
    except Exception as e:
        pytest.fail(f"Failed to create legal document schema: {e}")


def test_required_node_labels(neo4j_driver: Driver):
    """
    Test that all required node labels exist in the schema
    """
    # Create schema first to ensure labels exist
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Get all labels in the database
        result = session.run("CALL db.labels()")
        labels = [record["label"] for record in result]
        
        # Required labels from our schema
        required_labels = [
            "Document", "Chunk", "Field", "Scope", 
            "Article", "Person", "Organization"
        ]
        
        for label in required_labels:
            assert label in labels, f"Required label '{label}' not found in database"


def test_required_relationship_types(neo4j_driver: Driver):
    """
    Test that all required relationship types exist in the schema
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Get all relationship types in the database
        result = session.run("CALL db.relationshipTypes()")
        rel_types = [record["relationshipType"] for record in result]
        
        # Required relationship types from our schema
        required_rels = [
            "CONTAINS", "PART_OF", "BELONGS_TO", "APPLIES_IN",
            "AMENDS", "SUPERSEDES", "REFERENCES", "AUTHORED_BY"
        ]
        
        for rel in required_rels:
            assert rel in rel_types, f"Required relationship type '{rel}' not found in database"


def test_document_uniqueness_constraint(neo4j_driver: Driver):
    """
    Test that document uniqueness constraint prevents duplicate IDs
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Clean up any existing test documents
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")
        
        # Create a document with a specific ID
        test_id = "test_doc_constraint_12345"
        session.run(
            "CREATE (d:Document {id: $doc_id, title: 'Test Document', test_flag: true})",
            doc_id=test_id
        )
        
        # Try to create another document with the same ID - this should fail due to constraint
        try:
            session.run(
                "CREATE (d:Document {id: $doc_id, title: 'Duplicate Document', test_flag: true})",
                doc_id=test_id
            )
            # If we reach this line, the constraint didn't work
            pytest.fail("Document uniqueness constraint did not prevent duplicate ID")
        except Exception:
            # This is expected - the constraint should prevent duplicates
            pass
        
        # Clean up
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")


def test_indexes_exist(neo4j_driver: Driver):
    """
    Test that required indexes have been created
    """
    # Create all indexes and constraints
    create_all_indexes_and_constraints(neo4j_driver)
    
    validation_result = validate_indexes(neo4j_driver)
    
    missing_indexes = validation_result["indexes"]["missing"]
    missing_constraints = validation_result["constraints"]["missing"]
    
    assert len(missing_indexes) == 0, f"Missing indexes: {missing_indexes}"
    assert len(missing_constraints) == 0, f"Missing constraints: {missing_constraints}"


def test_basic_document_creation(neo4j_driver: Driver):
    """
    Test that we can create and query basic legal documents
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Clean up test data
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")
        
        # Create a test document
        result = session.run("""
            CREATE (d:Document {
                id: $id,
                title: $title,
                link: $link,
                doc_type: $doc_type,
                issue_date: $issue_date,
                effective_date: $effective_date,
                scope: $scope,
                status: $status,
                test_flag: true
            })
            RETURN d.id as id
        """, {
            "id": "test_doc_001",
            "title": "Test Legal Document",
            "link": "https://test.gov.vn/doc/001",
            "doc_type": "Decree",
            "issue_date": "01/01/2023",
            "effective_date": "15/01/2023",
            "scope": "National",
            "status": "Active"
        })
        
        record = result.single()
        assert record["id"] == "test_doc_001"
        
        # Query the document back
        query_result = session.run(
            "MATCH (d:Document {id: $id}) RETURN d.title as title, d.status as status",
            id="test_doc_001"
        )
        doc_record = query_result.single()
        assert doc_record["title"] == "Test Legal Document"
        assert doc_record["status"] == "Active"
        
        # Clean up
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")


def test_document_chunk_relationship(neo4j_driver: Driver):
    """
    Test that document-chunk relationship can be created and queried
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Clean up test data
        session.run("MATCH (n) WHERE n.test_flag = true DELETE n")
        
        # Create a document and a chunk
        session.run("""
            CREATE (d:Document {
                id: $doc_id,
                title: $title,
                test_flag: true
            }),
            (c:Chunk {
                id: $chunk_id,
                content: $content,
                test_flag: true
            })
        """, {
            "doc_id": "rel_test_doc_001",
            "title": "Document for Relationship Test",
            "chunk_id": "rel_test_chunk_001", 
            "content": "This is a test chunk of legal content"
        })
        
        # Create the relationship
        session.run("""
            MATCH (d:Document {id: $doc_id}), (c:Chunk {id: $chunk_id})
            CREATE (d)-[:CONTAINS]->(c)
        """, {
            "doc_id": "rel_test_doc_001",
            "chunk_id": "rel_test_chunk_001"
        })
        
        # Verify the relationship exists
        result = session.run("""
            MATCH (d:Document {id: $doc_id})-[r:CONTAINS]->(c:Chunk {id: $chunk_id})
            RETURN type(r) as rel_type, d.title as doc_title, c.content as chunk_content
        """, {
            "doc_id": "rel_test_doc_001",
            "chunk_id": "rel_test_chunk_001"
        })
        
        record = result.single()
        assert record["rel_type"] == "CONTAINS"
        assert record["doc_title"] == "Document for Relationship Test"
        assert record["chunk_content"] == "This is a test chunk of legal content"
        
        # Clean up
        session.run("MATCH (n) WHERE n.test_flag = true DELETE n")


def test_temporal_query_capability(neo4j_driver: Driver):
    """
    Test basic temporal query capabilities
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    with neo4j_driver.session() as session:
        # Clean up test data
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")
        
        # Create documents with different effective dates
        docs_data = [
            {"id": "temp_test_001", "title": "Old Document", "effective_date": "01/01/2020", "status": "Expired"},
            {"id": "temp_test_002", "title": "Current Document", "effective_date": "01/01/2023", "status": "Active"},
            {"id": "temp_test_003", "title": "Future Document", "effective_date": "01/01/2025", "status": "Pending"},
        ]
        
        for doc in docs_data:
            session.run("""
                CREATE (d:Document {
                    id: $id,
                    title: $title,
                    effective_date: $effective_date,
                    status: $status,
                    test_flag: true
                })
            """, doc)
        
        # Query for active documents
        result = session.run("""
            MATCH (d:Document) 
            WHERE d.status = 'Active'
            RETURN count(d) as active_count
        """)
        active_count = result.single()["active_count"]
        assert active_count == 1
        
        # Clean up
        session.run("MATCH (d:Document) WHERE d.test_flag = true DELETE d")


def test_schema_summary(neo4j_driver: Driver):
    """
    Test that schema summary function works correctly
    """
    # Create schema first
    create_legal_document_schema(neo4j_driver)
    
    summary = LegalDocumentSchema.get_schema_summary(neo4j_driver)
    
    # Check that required labels are present
    assert "Document" in summary["labels"]
    assert "Chunk" in summary["labels"]
    assert "Field" in summary["labels"]
    assert "Scope" in summary["labels"]
    
    # Check that required relationship types are present
    assert "CONTAINS" in summary["relationship_types"]
    assert "PART_OF" in summary["relationship_types"]
    assert "BELONGS_TO" in summary["relationship_types"]
    
    print(f"Schema summary: {len(summary['labels'])} labels, {len(summary['relationship_types'])} relationship types")


if __name__ == "__main__":
    # Run tests directly if called as main
    pytest.main([__file__, "-v"])