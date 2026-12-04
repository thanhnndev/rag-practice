import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # 1. Let's list some random Chunk node content to see what content looks like
        result = await session.run("MATCH (c:Chunk) RETURN c.id as id, c.content as content LIMIT 3")
        records = await result.data()
        print("Sample Chunk Content:")
        for r in records:
            print(f"  ID: {r['id']}")
            print(f"  Content: {r['content'][:150]}...")
            
        # 2. Test fulltext query with a single word "giáo"
        query_word = "giáo"
        print(f"\nTesting fulltext query for: '{query_word}'...")
        try:
            result = await session.run(
                'CALL db.index.fulltext.queryNodes("chunkFulltext", $query) YIELD node, score RETURN node.id as id, score LIMIT 3',
                {"query": query_word}
            )
            records = await result.data()
            print(f"Retrieved {len(records)} results:")
            for r in records:
                print(f"  ID: {r['id']}, Score: {r['score']}")
        except Exception as e:
            print(f"Error querying fulltext: {e}")

if __name__ == "__main__":
    asyncio.run(main())
