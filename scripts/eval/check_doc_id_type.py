import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check Document node ID property type
        result = await session.run("MATCH (d:Document) RETURN d.id as id LIMIT 3")
        records = await result.data()
        print("Document ID type check:")
        for r in records:
            val = r['id']
            print(f"  Value: {repr(val)}, Type: {type(val)}")
            
        # Check Chunk node doc_id property type
        result = await session.run("MATCH (c:Chunk) RETURN c.doc_id as doc_id LIMIT 3")
        records = await result.data()
        print("\nChunk doc_id type check:")
        for r in records:
            val = r['doc_id']
            print(f"  Value: {repr(val)}, Type: {type(val)}")

if __name__ == "__main__":
    asyncio.run(main())
