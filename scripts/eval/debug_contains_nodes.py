import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (s)-[r:CONTAINS]->(t) RETURN labels(s)[0] as source_label, labels(t)[0] as target_label, count(r) as count"
        )
        records = await result.data()
        print("CONTAINS Connection Schema:")
        for r in records:
            print(f"  (:{r['source_label']}) -[:CONTAINS]-> (:{r['target_label']}): {r['count']}")

if __name__ == "__main__":
    asyncio.run(main())
