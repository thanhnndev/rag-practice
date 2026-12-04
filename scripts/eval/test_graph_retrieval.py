import asyncio
from src.graphrag.retriever import GraphRAGRetriever

async def main():
    retriever = GraphRAGRetriever()
    query = "mức chi tập huấn bồi dưỡng giáo viên"
    print(f"Executing _graph_search_async for query: '{query}'...")
    results = await retriever._graph_search_async(query, limit=5)
    print(f"\nRetrieved {len(results)} results:")
    for i, r in enumerate(results):
        print(f"Result {i+1}:")
        print(f"  ID: {r.id}")
        print(f"  Content snippet: {r.content[:150]}...")
        print(f"  Score: {r.score}")
        print(f"  Metadata: {r.metadata}")

if __name__ == "__main__":
    asyncio.run(main())
