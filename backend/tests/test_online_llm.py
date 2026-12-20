import json

import pytest
import requests

from app.config import settings
from app.models import User
from app.services import online_llm
from app.services.llm import LLMUnavailable, OllamaClient, TokenDelta, ToolCall
from app.services.llm_select import get_llm
from app.services.online_llm import OnlineClient, to_openai_messages
from app.services.privacy import Redactor
from tests.test_assistant import use_llm  # noqa: F401  (a fixture)
from tests.test_assistant import FakeLLM, chat
from tests.test_documents import register


class FakeStream:
    def __init__(self, events=(), status_code=200, raw_lines=None, headers=None, error=None):
        self.headers, self._error = headers or {}, error
        lines = raw_lines or [f"data: {json.dumps(e)}" for e in events] + ["data: [DONE]"]
        self._lines, self.status_code, self.ok = [ln.encode() for ln in lines], status_code, status_code < 400

    def iter_lines(self):
        yield from self._lines

    def json(self):
        return {"error": {"message": self._error}}

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def client(names=("Popescu Ion",)) -> OnlineClient:
    return OnlineClient("https://api.example.com/v1/", "KEY", "big-model", Redactor(names=list(names)))


def delta(**d):
    return {"choices": [{"delta": d}]}


def test_tokens_and_split_tool_calls_are_assembled(monkeypatch):
    sent = {}

    def post(url, json, headers, stream, timeout):
        sent.update(url=url, body=json, headers=headers)
        return FakeStream([
            delta(content="Salut "), delta(content="lume"),
            delta(tool_calls=[{"index": 0, "id": "x", "function": {"name": "search_documents", "arguments": '{"query": "L'}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": 'DH", "sort": "date"}'}}]),
            delta(tool_calls=[{"index": 1, "function": {"name": "list_treatments", "arguments": ""}}]),
        ])

    monkeypatch.setattr(online_llm.requests, "post", post)
    items = list(client().chat([{"role": "user", "content": "q"}], [{"type": "function"}]))
    assert items == [
        TokenDelta("Salut "), TokenDelta("lume"),
        ToolCall("search_documents", {"query": "LDH", "sort": "date"}), ToolCall("list_treatments", {}),
    ]
    assert sent["url"] == "https://api.example.com/v1/chat/completions"
    assert sent["headers"] == {"Authorization": "Bearer KEY"}
    assert sent["body"]["model"] == "big-model" and sent["body"]["stream"] is True


def test_nothing_with_the_name_is_sent(monkeypatch):
    sent = {}
    monkeypatch.setattr(online_llm.requests, "post", lambda *a, **k: sent.update(body=k["json"]) or FakeStream([]))
    messages = [
        {"role": "system", "content": "prompt"},
        {"role": "user", "content": "Sunt Ion Popescu, CNP 1800101123456. Ce LDH am?"},
        {"role": "tool", "tool_name": "search_documents", "content": "[document: POPESCU ION, 2026-10-26]\nPacient: Popescu Ion\nLDH 185 U/L <225"},
    ]
    list(client().chat(messages, []))
    text = json.dumps(sent["body"], ensure_ascii=False).lower()
    assert "popescu" not in text and "1800101123456" not in text and "pacient" not in text
    assert "ldh 185 u/l <225" in text  # the medical content is still there
    assert "tools" not in sent["body"]  # no tools in the last round


def test_without_a_known_name_nothing_is_sent(monkeypatch):
    monkeypatch.setattr(online_llm.requests, "post", lambda *a, **k: pytest.fail("must not send"))
    with pytest.raises(LLMUnavailable, match="ANON_NAMES"):
        list(client(names=()).chat([{"role": "user", "content": "q"}], []))


def test_errors_have_clear_messages_without_the_response_body(monkeypatch):
    for status, message in [(401, "API key"), (403, "API key"), (402, "active plan"), (429, "limit"), (500, "returned an error")]:
        monkeypatch.setattr(online_llm.requests, "post", lambda *a, s=status, **k: FakeStream(status_code=s))
        with pytest.raises(LLMUnavailable, match=message):
            list(client().chat([], []))

    def refuse(*a, **k):
        raise requests.ConnectionError("dns")

    monkeypatch.setattr(online_llm.requests, "post", refuse)
    with pytest.raises(LLMUnavailable, match="cannot be reached"):
        list(client().chat([], []))


def test_conversion_to_the_openai_format_pairs_calls_and_results():
    ours = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "a", "arguments": {"query": "x"}}}, {"function": {"name": "b", "arguments": {}}}]},
        {"role": "tool", "tool_name": "a", "content": "r1"},
        {"role": "tool", "tool_name": "b", "content": "r2"},
    ]
    out = to_openai_messages(ours)
    calls = out[1]["tool_calls"]
    assert out[1]["content"] is None and [c["id"] for c in calls] == ["call_1", "call_2"]
    assert json.loads(calls[0]["function"]["arguments"]) == {"query": "x"}
    assert [(m["tool_call_id"], m["content"]) for m in out[2:]] == [("call_1", "r1"), ("call_2", "r2")]


def test_the_mode_comes_from_the_environment_settings(monkeypatch):
    user = User(email="ion.popescu@x.io")
    for name in ("online_llm_url", "online_llm_api_key", "online_llm_model", "anon_names", "anon_terms"):
        monkeypatch.setattr(settings, name, "")  # the developer's real .env must not leak into tests
    monkeypatch.setattr(settings, "llm_mode", "local")
    assert isinstance(get_llm(user), OllamaClient)  # default: local

    monkeypatch.setattr(settings, "llm_mode", "online")
    unconfigured = get_llm(user)  # missing settings: a clear message in the chat, not a crash
    with pytest.raises(LLMUnavailable, match="ONLINE_LLM_URL"):
        list(unconfigured.chat([], []))

    monkeypatch.setattr(settings, "online_llm_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "online_llm_api_key", "KEY")
    monkeypatch.setattr(settings, "online_llm_model", "big")
    monkeypatch.setattr(settings, "anon_names", "Popescu Ion, Ion Popescu")
    monkeypatch.setattr(settings, "anon_terms", "Strada Mare 5")
    online = get_llm(user)
    assert isinstance(online, OnlineClient) and online.model == "big"
    assert online.redactor.names == ["Popescu Ion", "Ion Popescu", "popescu"]  # env + email hints (words of 4+ letters)
    assert online.redactor.terms == ["Strada Mare 5"]


def test_misconfigured_online_mode_shows_a_message_in_the_chat(client, monkeypatch):
    for name in ("online_llm_url", "online_llm_api_key", "online_llm_model"):
        monkeypatch.setattr(settings, name, "")
    monkeypatch.setattr(settings, "llm_mode", "online")
    h = register(client)
    _, events = chat(client, h, {"role": "user", "content": "q"})
    assert events[0]["type"] == "error" and "ONLINE_LLM_URL" in events[0]["text"]


def test_a_per_minute_limit_is_waited_out_once(monkeypatch):
    waits, answers = [], [
        FakeStream(status_code=429, headers={"retry-after": "3"}, error="Limit 8000 per minute, try again in 3s"),
        FakeStream([delta(content="ok")]),
    ]
    monkeypatch.setattr(online_llm.time, "sleep", waits.append)
    monkeypatch.setattr(online_llm.requests, "post", lambda *a, **k: answers.pop(0))
    assert list(client().chat([{"role": "user", "content": "q"}], [])) == [TokenDelta("ok")]
    assert waits == [3.0] and answers == []


def test_a_long_or_repeated_limit_is_reported_with_the_providers_reason(monkeypatch):
    waits, calls = [], []
    monkeypatch.setattr(online_llm.time, "sleep", waits.append)

    def post(*a, **k):
        calls.append(1)
        return FakeStream(status_code=429, headers={"retry-after": "3600"}, error="Daily limit of 100 requests reached")

    monkeypatch.setattr(online_llm.requests, "post", post)
    with pytest.raises(LLMUnavailable, match="Daily limit of 100 requests reached"):
        list(client().chat([], []))
    assert waits == [] and len(calls) == 1  # an hour is not worth waiting for

    calls.clear()
    monkeypatch.setattr(
        online_llm.requests, "post",
        lambda *a, **k: calls.append(1) or FakeStream(status_code=429, headers={"retry-after": "2"}, error="busy"),
    )
    with pytest.raises(LLMUnavailable, match="busy"):
        list(client().chat([], []))
    assert waits == [2.0] * online_llm.MAX_RETRIES and len(calls) == online_llm.MAX_RETRIES + 1


def test_the_prompt_mentions_removed_data_only_for_the_online_model(client, storage, use_llm):
    from tests.test_assistant import FakeLLM, chat

    class Online(FakeLLM):
        privacy_note = Redactor(names=["Ion Popescu"]).note_for_the_model

    h = register(client)
    for llm in (FakeLLM([TokenDelta("a")]), Online([TokenDelta("b")])):
        use_llm(llm)
        chat(client, h, {"role": "user", "content": "q"})
        system = llm.calls[0][0][0]["content"]
        assert "fără Markdown" in system  # in both modes
        assert ("eliminate intenționat" in system) == isinstance(llm, Online)
