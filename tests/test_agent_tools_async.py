import asyncio
import importlib
import sys
from types import ModuleType
from types import SimpleNamespace

import pytest


class FakeConfigBuilder:
    def build_config(self, query: str):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise AssertionError("build_config should not run on the active event loop")
        return SimpleNamespace(is_faq_shortcut=False, faq_answer=None)


class FakeLegalEngine:
    async def retrieve_with_config(self, query: str, config):
        return SimpleNamespace(
            results=[
                {
                    "content": "Quy định mẫu",
                    "metadata": {
                        "title": "Văn bản mẫu",
                        "status": "active",
                        "scope": "education",
                        "link": "https://example.test/doc",
                    },
                    "score": 0.9,
                }
            ],
            total_results=1,
            execution_time=0.01,
            search_type="hybrid",
        )


@pytest.fixture
def loaded_tools(monkeypatch):
    retriever_module = ModuleType("src.graphrag.retriever")
    retriever_module.GraphRAGRetriever = FakeLegalEngine

    pipeline_builder_module = ModuleType("src.graphrag.pipeline_builder")
    pipeline_builder_module.PipelineConfigBuilder = FakeConfigBuilder

    config_module = ModuleType("src.graphrag.config")
    config_module.GraphRAGConfig = SimpleNamespace

    monkeypatch.setitem(sys.modules, "src.graphrag.retriever", retriever_module)
    monkeypatch.setitem(sys.modules, "src.graphrag.pipeline_builder", pipeline_builder_module)
    monkeypatch.setitem(sys.modules, "src.graphrag.config", config_module)

    import src.agent.tools as tools_module

    return importlib.reload(tools_module)


def test_async_execute_tool_awaits_search_without_nested_event_loop(loaded_tools):
    result = asyncio.run(
        loaded_tools.async_execute_tool(
            "search_legal_knowledge",
            {"query": "quy định học phí"},
        )
    )

    assert "I found 1 relevant legal snippets" in result
    assert "Văn bản mẫu" in result


def test_sync_execute_tool_can_be_called_from_running_event_loop(loaded_tools):
    async def call_sync_tool():
        return loaded_tools.execute_tool(
            "search_legal_knowledge",
            {"query": "quy định học phí"},
        )

    result = asyncio.run(call_sync_tool())

    assert "I found 1 relevant legal snippets" in result
    assert "Văn bản mẫu" in result
