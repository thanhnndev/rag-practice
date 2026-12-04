import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check what relationships Chunk nodes have
        result = await session.run(
            "MATCH (c:Chunk)-[r]->(n) RETURN labels(n)[0] as target_label, type(r) as rel_type, count(c) as count"
        )
        records = await result.data()
        print("Chunk Outgoing Relationships:")
        for r in records:
            print(f"  Chunk -[:{r['rel_type']}]-> (:{r['target_label']}): {r['count']}")
            
        # Check incoming relationships to Chunk nodes
        result = await session.run(
            "MATCH (n)-[r]->(c:Chunk) RETURN labels(n)[0] as source_label, type(r) as rel_type, count(c) as count"
        )
        records = await result.data()
        print("\nChunk Incoming Relationships:")
        for r in records:
            print(f"  (:{r['source_label']}) -[:{r['rel_type']}]-> Chunk: {r['count']}")

if __name__ == "__main__":
    asyncio.run(main())
