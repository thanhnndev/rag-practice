import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check if there are Chunk nodes connected to anything else or unconnected
        result = await session.run(
            "MATCH (c:Chunk) "
            "RETURN "
            "  count(c) as total_chunks, "
            "  sum(case when exists((c)-[:PART_OF]->()) then 1 else 0 end) as with_part_of_outgoing, "
            "  sum(case when exists(()-[:PART_OF]->(c)) then 1 else 0 end) as with_part_of_incoming"
        )
        record = await result.single()
        print("Chunk PART_OF stats:")
        print(f"  Total Chunks: {record['total_chunks']}")
        print(f"  With outgoing PART_OF: {record['with_part_of_outgoing']}")
        print(f"  With incoming PART_OF: {record['with_part_of_incoming']}")
        
        # Check other relationship types in the database
        result = await session.run(
            "MATCH (c:Chunk)-[r]-(n) "
            "RETURN type(r) as rel_type, labels(n)[0] as other_label, count(c) as count LIMIT 10"
        )
        records = await result.data()
        print("\nAny Relationship of Chunk:")
        for r in records:
            print(f"  Chunk - {r['rel_type']} - {r['other_label']}: {r['count']}")

if __name__ == "__main__":
    asyncio.run(main())
