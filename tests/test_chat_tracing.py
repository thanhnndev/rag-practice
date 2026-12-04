"""One chat request must produce one trace tree: a "chat" root with every step under it."""
import asyncio
from contextlib import contextmanager

from src.api import chat_router
from src.core import langfuse_tracing


class _Span:
    def __init__(self):
        self.id, self.trace_id = "root-span", "trace-1"
        self.output, self.ended = None, 0

    def update(self, output=None, **_):
        self.output = output

    def end(self):
        self.ended += 1


class _Client:
    def __init__(self):
        self.roots, self.children = [], []

    def start_observation(self, **kwargs):
        self.roots.append((kwargs["name"], _Span()))
        return self.roots[-1][1]

    @contextmanager
    def start_as_current_observation(self, **kwargs):
        self.children.append(kwargs)
        yield _Span()


def test_routing_nests_under_the_request_root(monkeypatch):
    client = _Client()
    monkeypatch.setattr(langfuse_tracing, "is_tracing_enabled", lambda: True)
    monkeypatch.setattr(langfuse_tracing, "get_client", lambda: client)

    async def route(query, has_context):
        return "Xin chào!", "chitchat", 0.9

    monkeypatch.setattr(chat_router, "_handle_route", route)

    async def consume():
        return [e async for e in chat_router._stream_event_generator("xin chào", None, "user", None)]

    events = asyncio.run(consume())

    assert [name for name, _ in client.roots] == ["chat"]
    root = client.roots[0][1]
    assert (root.ended, root.output) == (1, "Xin chào!")
    assert [c["name"] for c in client.children] == ["guardrail_and_routing"]
    assert client.children[0]["trace_context"] == {"trace_id": "trace-1", "parent_span_id": "root-span"}
    assert '"trace_id": "trace-1"' in events[-1]
