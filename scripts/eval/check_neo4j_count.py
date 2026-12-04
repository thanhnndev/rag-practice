import asyncio
from src.neo4j.neo4j_connection import get_async_neo4j_driver

async def main():
    driver = get_async_neo4j_driver()
    async with driver.session() as session:
        # Check node counts
        result = await session.run("MATCH (n) RETURN labels(n)[0] as label, count(n) as count")
        records = await result.data()
        print("Nodes count:")
        for r in records:
            print(f"  {r['label']}: {r['count']}")
            
        # Check relationship counts
        result = await session.run("MATCH ()-[r]->() RETURN type(r) as type, count(r) as count")
        records = await result.data()
        print("\nRelationships count:")
        for r in records:
            print(f"  {r['type']}: {r['count']}")
            
        # Check indexes
        result = await session.run("SHOW INDEXES")
        records = await result.data()
        print("\nIndexes:")
        for r in records:
            print(f"  Name: {r['name']}, State: {r['state']}, Type: {r['type']}, Properties: {r['properties']}")

if __name__ == "__main__":
    asyncio.run(main())
