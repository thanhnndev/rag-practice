import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import re
import time
from typing import Optional
from src.core.config import LOG_LEVEL
from src.core.langfuse_tracing import observe, get_current_span

logging.basicConfig(level=LOG_LEVEL)
logger = logging.getLogger(__name__)

from src.graphrag.pipeline_builder import PipelineConfigBuilder
from src.services import legal_retrieval

TOP_K = 5
config_builder = PipelineConfigBuilder()  # query routing, including the FAQ shortcut


def _inject_tool_metadata(results: list, start_time: float) -> None:
    """Attach retrieval metadata to the current Langfuse span."""
    try:
        span = get_current_span()
        if span is None:
            return
        span.update(metadata={
            "result_count": len(results),
            "sources": [f"{r['metadata']['doc_number']} Điều {r['metadata']['article_number']}" for r in results],
            "amendments": sum(len(r["amendments"]) for r in results),
            "latency_ms": (time.time() - start_time) * 1000,
        })
    except Exception as e:
        logger.debug("tracing_metadata_error", extra={"error": str(e)})


def _render(query: str, results: list) -> str:
    note = legal_retrieval.missing_citation_note(query)
    if results:
        body = legal_retrieval.format_context(results)
    else:
        logger.info("empty_search_results", extra={"query": query})
        body = f"No relevant legal regulations found matching your query: '{query}'"
    return f"{note}\n\n{body}" if note else body


_FILLER_PATTERNS = [
    r"\b(tôi|em|mình|anh|chị|bạn)\s+(muốn|cần|định)\s+(hỏi|biết|tra cứu|xem|tìm)\b",
    r"\b(vui lòng|làm ơn|cho tôi hỏi|cho mình hỏi|cho em hỏi)\b",
    r"\b(tư vấn giúp|giúp tôi|giúp mình|giúp em)\b",
    r"\b(có thể cho tôi biết|có thể cho mình biết)\b",
    r"\bthì sao\b",
    r"\bvậy còn\b",
    r"\bcòn\s+\w+\s+thì\s+sao\b",
    r"\bnhư thế nào\b",
]


def _sanitize_search_query(query: str) -> str:
    """Strip filler words and colloquial particles that harm BM25 / keyword search.

    Removes polite openers, filler questions, and trailing particles
    (e.g. 'tôi muốn tra cứu', 'vậy còn', 'ạ', 'nhé') so the search
    engine receives only the core legal keywords.
    """
    q = query.strip()
    for pattern in _FILLER_PATTERNS:
        q = re.sub(pattern, " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\s+", " ", q).strip()
    while True:
        new_q = re.sub(r'\s*(đi|nhé|ạ|nha|nhỉ|thôi|vậy)\s*$', '', q, flags=re.IGNORECASE)
        if new_q == q:
            break
        q = new_q
    q = re.sub(r"[?！？.。，,!\s]+$", "", q)
    return q.strip()


@observe(name='search_legal_knowledge', as_type='retriever')
async def async_search_legal_knowledge(query: str, pre_routed: dict = None) -> str:
    # Sanitize query to strip colloquial particles that harm BM25/keyword search.
    # This covers ALL call paths: force_legal_search in streaming.py AND
    # model-generated tool calls from both streaming.py and agent.py.
    logger.info(
        "tool_raw_query",
        extra={
            "raw_query": query,
        },
    )
    query = _sanitize_search_query(query)
    logger.info(
        "tool_input_query",
        extra={
            "query": query,
            "pre_routed": pre_routed is not None,
        },
    )
    start_time = time.time()
    try:
        config = await asyncio.to_thread(config_builder.build_config, query, TOP_K, pre_routed)

        # FAQ shortcut — skip retrieval entirely
        if config.is_faq_shortcut and config.faq_answer:
            logger.info(f"FAQ shortcut used for: {query[:50]}...")
            return f"FAQ: {config.faq_answer}"

        # Legal-aware retrieval: hybrid search, rerank, parent article and amendment graph
        results = await asyncio.to_thread(legal_retrieval.retrieve, query, TOP_K)
        _inject_tool_metadata(results, start_time)
        return await asyncio.to_thread(_render, query, results)
    except Exception as e:
        logger.error(f"Error in search_legal_knowledge tool: {e}", exc_info=True)
        try:
            span = get_current_span()
            if span is not None:
                span.update(metadata={
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                })
        except Exception as te:
            logger.debug("langfuse_annotation_error", extra={"error": str(te)})
        return f"Error during search: {str(e)}"


def _run_async_tool_sync(query: str) -> str:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(async_search_legal_knowledge(query))

    # This path is a compatibility guard for sync callers accidentally invoked
    # inside an async loop. Async paths should call async_execute_tool instead.
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(async_search_legal_knowledge(query)))
        return future.result()


def search_legal_knowledge(query: str) -> str:
    return _run_async_tool_sync(query)


SEARCH_TOOL_NAME = "search_legal_knowledge"

# Registry of the agent's tools, exposed by GET /api/tools. The agent registers the same
# names and descriptions with Pydantic AI (see src/agent/agent.py).
TOOLS = {
    SEARCH_TOOL_NAME: {
        "description": "Search for Vietnamese legal documents based on a semantic query.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The legal question or keywords to search for.",
                }
            },
            "required": ["query"],
        },
    },
}


def get_tool_schemas():
    """Return the tools in OpenAI function-calling format."""
    return [
        {"type": "function", "function": {"name": name, **tool}}
        for name, tool in TOOLS.items()
    ]


@observe(name="execute_tool", as_type="tool")
def execute_tool(name: str, args: dict):
    if name == "search_legal_knowledge":
        return search_legal_knowledge(**args)
    return f"Tool {name} not found."


@observe(name="async_execute_tool", as_type="tool")
async def async_execute_tool(name: str, args: dict, pre_routed: dict = None):
    if name == "search_legal_knowledge":
        return await async_search_legal_knowledge(**args, pre_routed=pre_routed)
    return f"Tool {name} not found."
