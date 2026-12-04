import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check Article relationships
        result = await session.run(
            "MATCH (a:Article)-[r]->(n) RETURN labels(n)[0] as target_label, type(r) as rel_type, count(a) as count"
        )
        records = await result.data()
        print("Article Outgoing Relationships:")
        for r in records:
            print(f"  Article -[:{r['rel_type']}]-> (:{r['target_label']}): {r['count']}")
            
        result = await session.run(
            "MATCH (n)-[r]->(a:Article) RETURN labels(n)[0] as source_label, type(r) as rel_type, count(a) as count"
        )
        records = await result.data()
        print("\nArticle Incoming Relationships:")
        for r in records:
            print(f"  (:{r['source_label']}) -[:{r['rel_type']}]-> Article: {r['count']}")

if __name__ == "__main__":
    asyncio.run(main())
