import asyncio
import importlib
import sys
from types import ModuleType
from types import SimpleNamespace

import pytest


class FakeConfigBuilder:
    def build_config(self, query: str, top_k: int = 5, pre_routed: dict = None):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise AssertionError("build_config should not run on the active event loop")
        return SimpleNamespace(is_faq_shortcut=False, faq_answer=None)


def fake_retrieve(query: str, top_k: int = 5):
    return [
        {
            "content": "Quy định mẫu",
            "article_text": "Quy định mẫu",
            "metadata": {
                "title": "Văn bản mẫu", "doc_type": "Luật", "doc_number": "01/2020/QH14",
                "article_number": "1", "article_title": "Mẫu", "status": "Còn hiệu lực",
                "issue_date": "01/01/2020", "effective_date": "01/07/2020",
                "link": "https://example.test/doc",
            },
            "amendments": [],
            "relations": [],
        }
    ]


@pytest.fixture
def loaded_tools(monkeypatch):
    pipeline_builder_module = ModuleType("src.graphrag.pipeline_builder")
    pipeline_builder_module.PipelineConfigBuilder = FakeConfigBuilder
    monkeypatch.setitem(sys.modules, "src.graphrag.pipeline_builder", pipeline_builder_module)

    import src.agent.tools as tools_module

    tools = importlib.reload(tools_module)
    monkeypatch.setattr(tools.legal_retrieval, "retrieve", fake_retrieve)
    monkeypatch.setattr(tools.legal_retrieval, "missing_citation_note", lambda query: "")
    return tools


def test_async_execute_tool_awaits_search_without_nested_event_loop(loaded_tools):
    result = asyncio.run(
        loaded_tools.async_execute_tool(
            "search_legal_knowledge",
            {"query": "quy định học phí"},
        )
    )

    assert "Quy định mẫu" in result
    assert "Văn bản mẫu" in result


def test_sync_execute_tool_can_be_called_from_running_event_loop(loaded_tools):
    async def call_sync_tool():
        return loaded_tools.execute_tool(
            "search_legal_knowledge",
            {"query": "quy định học phí"},
        )

    result = asyncio.run(call_sync_tool())

    assert "Quy định mẫu" in result
    assert "Văn bản mẫu" in result
