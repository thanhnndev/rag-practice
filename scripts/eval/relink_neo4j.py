import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        print("🗑️ Deleting incorrect unlabeled nodes and relations...")
        result = await session.run("MATCH (n) WHERE labels(n) = [] DETACH DELETE n")
        summary = await result.consume()
        print(f"  Deleted unlabeled nodes: {summary.counters.nodes_deleted}")
        
        print("\n🔗 Linking Chunks to Documents via CONTAINS ((d:Document)-[:CONTAINS]->(c:Chunk))...")
        # Ensure c.doc_id is a string matching d.id
        result = await session.run(
            "MATCH (c:Chunk), (d:Document) "
            "WHERE d.id = c.doc_id "
            "MERGE (d)-[r:CONTAINS]->(c) "
            "RETURN count(r) as count"
        )
        record = await result.single()
        print(f"  Created CONTAINS relationships: {record['count']}")
        
        print("\n🔗 Linking Chunks to Documents via PART_OF ((c:Chunk)-[:PART_OF]->(d:Document))...")
        result = await session.run(
            "MATCH (c:Chunk), (d:Document) "
            "WHERE d.id = c.doc_id "
            "MERGE (c)-[r:PART_OF]->(d) "
            "RETURN count(r) as count"
        )
        record = await result.single()
        print(f"  Created PART_OF relationships: {record['count']}")

if __name__ == "__main__":
    asyncio.run(main())
