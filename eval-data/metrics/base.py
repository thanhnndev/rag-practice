from abc import ABC, abstractmethod
import time
from typing import Dict, Any, List

class BaseEvalTask(ABC):
    """Base class for all evaluation tasks"""
    
    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    async def run(self, **kwargs) -> Dict[str, Any]:
        """Execute the evaluation task"""
        pass

class TestSuite:
    """Manages and executes multiple evaluation tasks"""
    
    def __init__(self):
        self.tasks: List[BaseEvalTask] = []

    def add_task(self, task: BaseEvalTask):
        self.tasks.append(task)
        return self

    async def run_all(self):
        results = {}
        for task in self.tasks:
            print(f"🏃 Running task: {task.name}")
            start = time.time()
            try:
                results[task.name] = await task.run()
                print(f"✅ {task.name} finished in {time.time() - start:.2f}s")
            except Exception as e:
                print(f"❌ {task.name} failed: {e}")
                results[task.name] = {"error": str(e)}
        return results
