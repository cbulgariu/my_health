import json

import pytest
import requests

from app.services import llm as llm_module
from app.services.llm import LLMUnavailable, OllamaClient, TokenDelta, ToolCall


class FakeResponse:
    def __init__(self, lines=(), status_code=200):
        self._lines, self.status_code = [json.dumps(x).encode() for x in lines], status_code
        self.ok = status_code < 400

    def iter_lines(self):
        yield from self._lines

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def client() -> OllamaClient:
    return OllamaClient("http://ollama:11434/", "m", 4096)


def test_parses_tokens_and_tool_calls_and_sends_the_right_request(monkeypatch):
    sent = {}

    def fake_post(url, json, stream, timeout):
        sent.update(url=url, body=json, stream=stream)
        return FakeResponse([
            {"message": {"content": "Sal"}},
            {"message": {"content": "ut"}},
            {"message": {"tool_calls": [{"function": {"name": "search_documents", "arguments": {"query": "TGO"}}}]}},
            {"message": {"content": ""}, "done": True},
        ])

    monkeypatch.setattr(llm_module.requests, "post", fake_post)
    items = list(client().chat([{"role": "user", "content": "q"}], [{"type": "function"}]))
    assert items == [TokenDelta("Sal"), TokenDelta("ut"), ToolCall("search_documents", {"query": "TGO"})]
    assert sent["url"] == "http://ollama:11434/api/chat" and sent["stream"] is True
    assert sent["body"]["model"] == "m" and sent["body"]["think"] is False
    assert sent["body"]["options"]["num_ctx"] == 4096


def test_unreachable_server_and_missing_model_have_helpful_messages(monkeypatch):
    def refuse(*a, **k):
        raise requests.ConnectionError("no route")

    monkeypatch.setattr(llm_module.requests, "post", refuse)
    with pytest.raises(LLMUnavailable, match="--profile assistant"):
        list(client().chat([], []))

    monkeypatch.setattr(llm_module.requests, "post", lambda *a, **k: FakeResponse(status_code=404))
    with pytest.raises(LLMUnavailable, match="ollama pull m"):
        list(client().chat([], []))

    monkeypatch.setattr(llm_module.requests, "post", lambda *a, **k: FakeResponse(status_code=500))
    with pytest.raises(LLMUnavailable):
        list(client().chat([], []))
