import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Test 1: Raw phrase query
        query1 = "mức chi tập huấn bồi dưỡng giáo viên"
        result = await session.run(
            'CALL db.index.fulltext.queryNodes("chunkFulltext", $query) YIELD node, score RETURN count(node) as count',
            {"query": query1}
        )
        print(f"Query 1: '{query1}' -> count: {await result.single()}")
        
        # Test 2: Phrase query with Lucene OR operators
        # E.g. "mức OR chi OR tập OR huấn OR bồi OR dưỡng OR giáo OR viên"
        words = [w for w in query1.replace(",", " ").replace("-", " ").split() if len(w) > 2]
        query2 = " OR ".join(words)
        result = await session.run(
            'CALL db.index.fulltext.queryNodes("chunkFulltext", $query) YIELD node, score RETURN count(node) as count',
            {"query": query2}
        )
        print(f"Query 2 (OR): '{query2}' -> count: {await result.single()}")
        
        # Test 3: Phrase query with Lucene AND operators
        # E.g. "mức AND chi"
        query3 = " AND ".join(words[:4])
        result = await session.run(
            'CALL db.index.fulltext.queryNodes("chunkFulltext", $query) YIELD node, score RETURN count(node) as count',
            {"query": query3}
        )
        print(f"Query 3 (AND first 4 words): '{query3}' -> count: {await result.single()}")

if __name__ == "__main__":
    asyncio.run(main())
