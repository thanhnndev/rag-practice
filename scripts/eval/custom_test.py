import asyncio
from pathlib import Path
import sys

# Fix imports
project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.append(project_root)

from eval.metrics.base import BaseEvalTask, TestSuite
from src.graphrag.retriever import GraphRAGRetriever

class HealthCheckTask(BaseEvalTask):
    """A simple task to check system health"""
    def __init__(self):
        super().__init__("System Health Check")
        self.retriever = GraphRAGRetriever()

    async def run(self, **kwargs):
        health = self.retriever.health_check()
        return health

class TopResultScoreTask(BaseEvalTask):
    """Task to check the score of the top result for a specific query"""
    def __init__(self, query: str):
        super().__init__(f"Top Score for '{query[:20]}...'")
        self.query = query
        self.retriever = GraphRAGRetriever()

    async def run(self, **kwargs):
        resp = await self.retriever.retrieve_hybrid(self.query, limit=1)
        if resp.results:
            return {"query": self.query, "top_score": resp.results[0]['score'], "source": resp.results[0]['source']}
        return {"query": self.query, "error": "No results found"}

async def main():
    suite = TestSuite()
    suite.add_task(HealthCheckTask())
    suite.add_task(TopResultScoreTask("quy định về học phí đại học"))
    suite.add_task(TopResultScoreTask("thời gian thực hiện hợp đồng"))
    
    results = await suite.run_all()
    print("\n📝 FINAL RESULTS:")
    import json
    print(json.dumps(results, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())
