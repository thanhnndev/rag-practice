import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check Document-CONTAINS-Chunk relations
        result = await session.run(
            "MATCH (d:Document)-[r:CONTAINS]->(c:Chunk) RETURN count(r) as count"
        )
        print(f"Total CONTAINS relationships in DB: {await result.single()}")
        
        # Check if there are Chunk nodes with doc_id property but no CONTAINS relationship
        result = await session.run(
            "MATCH (c:Chunk) WHERE NOT (c)<-[:CONTAINS]-() RETURN count(c) as count"
        )
        print(f"Chunks without incoming CONTAINS: {await result.single()}")
        
        # Check if there is some Document that does not exist in Neo4j but is referenced by Chunk doc_id
        result = await session.run(
            "MATCH (c:Chunk) "
            "WITH c WHERE NOT exists((:Document {id: c.doc_id})) "
            "RETURN c.doc_id as doc_id, count(c) as count LIMIT 5"
        )
        records = await result.data()
        print("\nChunks referencing non-existent Document IDs:")
        for r in records:
            print(f"  Doc ID: {r['doc_id']}, Count: {r['count']}")

if __name__ == "__main__":
    asyncio.run(main())
