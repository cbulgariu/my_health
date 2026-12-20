"""An online model behind an OpenAI-style chat API, with personal data removed first."""

import json
import time
from collections.abc import Iterator
from typing import Any

import requests

from app.services.llm import LLMUnavailable, TokenDelta, ToolCall
from app.services.privacy import Redactor


def to_openai_messages(messages: list[dict]) -> list[dict]:
    """Our (Ollama-style) messages -> OpenAI style: tool calls get ids and string arguments."""
    out: list[dict] = []
    pending: list[str] = []
    counter = 0
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            calls = []
            pending = []
            for c in m["tool_calls"]:
                counter += 1
                pending.append(f"call_{counter}")
                fn = c["function"]
                calls.append(
                    {
                        "id": pending[-1],
                        "type": "function",
                        "function": {"name": fn["name"], "arguments": json.dumps(fn["arguments"])},
                    }
                )
            out.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": calls})
        elif m["role"] == "tool":
            out.append(
                {"role": "tool", "tool_call_id": pending.pop(0) if pending else "call_0", "content": m["content"]}
            )
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def _retry_after(response) -> float:
    try:
        return float(response.headers.get("retry-after", 1000))
    except (TypeError, ValueError, AttributeError):
        return 1000.0


def _reason(response) -> str:
    """The provider's own explanation of a rate limit (which limit, how long to wait), shortened.

    Limit messages describe numbers, not the request, so they are safe to show.
    """
    try:
        return str(response.json()["error"]["message"])[:200]
    except Exception:  # noqa: BLE001 - any shape of body: just say nothing more
        return "no details"


MAX_PROMPT_CHARS = 8000  # about 3,000 tokens: with the answer, one request stays under an 8,000 tokens/minute plan
MAX_RETRIES = 4  # a broad question makes several requests; each may have to wait for the minute to pass
MAX_AUTO_WAIT = 60  # seconds: a per-minute limit clears by itself (the chat sends pings meanwhile), so wait for it


class OnlineClient:
    max_prompt_chars = MAX_PROMPT_CHARS  # the agent shrinks old tool results to fit

    def __init__(self, url: str, api_key: str, model: str, redactor: Redactor) -> None:
        self.url, self.api_key, self.model, self.redactor = url.rstrip("/"), api_key, model, redactor
        self.privacy_note = redactor.note_for_the_model  # the agent adds it to the system prompt

    def _post(self, body: dict[str, Any]):
        """Send the request. If the per-minute limit is hit, wait and try again, a few times."""
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = requests.post(
                    f"{self.url}/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    stream=True,
                    timeout=(10, 120),
                )
            except requests.RequestException as exc:
                raise LLMUnavailable("The online assistant cannot be reached") from exc
            wait = _retry_after(response)
            if response.status_code == 429 and attempt < MAX_RETRIES and wait <= MAX_AUTO_WAIT:
                response.close()
                time.sleep(wait)  # nothing was streamed yet, so trying again is safe
                continue
            return response

    def chat(self, messages: list[dict], tools: list[dict]) -> Iterator[TokenDelta | ToolCall]:
        # Fail closed: without a known name, "removing the name" would silently remove nothing.
        if not self.redactor.has_identity:
            raise LLMUnavailable("Online mode needs ANON_NAMES in .env, so your name can be removed first")
        body: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(self.redactor.clean_messages(messages)),
            "stream": True,
            "temperature": 0.2,
        }
        if tools:
            body["tools"] = tools
        response = self._post(body)
        with response:
            if response.status_code in (401, 403):
                raise LLMUnavailable("The online service rejected the API key")
            if response.status_code == 402:
                raise LLMUnavailable(
                    "The online service needs an active plan or budget for this key (HTTP 402). "
                    "Activate a plan or add a budget in the provider's console"
                )
            if response.status_code == 429:
                raise LLMUnavailable(f"The online service limit was reached ({_reason(response)}). Try again later")
            if not response.ok:  # the body is not shown: it may repeat parts of the request
                raise LLMUnavailable("The online assistant returned an error")
            calls: dict[int, dict[str, str]] = {}  # tool calls arrive in pieces, grouped by index
            try:
                for raw in response.iter_lines():
                    line = raw.decode() if isinstance(raw, bytes) else raw
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    for choice in json.loads(data).get("choices", []):
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            yield TokenDelta(delta["content"])
                        for piece in delta.get("tool_calls") or []:
                            slot = calls.setdefault(piece.get("index", 0), {"name": "", "arguments": ""})
                            fn = piece.get("function") or {}
                            slot["name"] += fn.get("name") or ""
                            slot["arguments"] += fn.get("arguments") or ""
            except (requests.RequestException, ValueError) as exc:
                raise LLMUnavailable("The connection to the online assistant was interrupted") from exc
        for _, slot in sorted(calls.items()):
            try:
                arguments = json.loads(slot["arguments"] or "{}")
            except ValueError:
                arguments = {}
            yield ToolCall(slot["name"], arguments if isinstance(arguments, dict) else {})
