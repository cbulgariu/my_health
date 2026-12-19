"""The language model behind the assistant.

Services talk to the small `LLMClient` interface, like `FileStorage` for files. Today there is
one implementation (Ollama, running locally, free). Messages use Ollama's chat format
({"role", "content", "tool_calls"...}); another provider would convert in its own class.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

import requests

from app.config import settings


class LLMUnavailable(Exception):
    """The model cannot be reached or is not installed. The message is safe to show the user."""


@dataclass(frozen=True)
class TokenDelta:
    text: str


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


class LLMClient(Protocol):
    def chat(self, messages: list[dict], tools: list[dict]) -> Iterator[TokenDelta | ToolCall]:
        """Send the conversation; yield the answer piece by piece and any tool calls."""
        ...


class OllamaClient:
    def __init__(self, url: str, model: str, num_ctx: int) -> None:
        self.url, self.model, self.num_ctx = url.rstrip("/"), model, num_ctx

    def chat(self, messages: list[dict], tools: list[dict]) -> Iterator[TokenDelta | ToolCall]:
        body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": True,
            "think": False,  # skip the model's long hidden reasoning: much faster on a CPU
            "options": {"num_ctx": self.num_ctx, "temperature": 0.2},
        }
        try:
            # (connect timeout, wait for the next piece). A cold CPU model can take a while.
            response = requests.post(f"{self.url}/api/chat", json=body, stream=True, timeout=(5, 300))
        except requests.RequestException as exc:
            raise LLMUnavailable(
                "The assistant is not running. Start it with: docker compose --profile assistant up -d"
            ) from exc
        with response:
            if response.status_code == 404:
                raise LLMUnavailable(
                    f"The model is not installed. Run: docker compose exec ollama ollama pull {self.model}"
                )
            if not response.ok:
                raise LLMUnavailable("The assistant returned an error")
            try:
                for line in response.iter_lines():
                    if not line:
                        continue
                    message = json.loads(line).get("message", {})
                    if message.get("content"):
                        yield TokenDelta(message["content"])
                    for call in message.get("tool_calls") or []:
                        fn = call.get("function", {})
                        yield ToolCall(fn.get("name", ""), fn.get("arguments") or {})
            except (requests.RequestException, ValueError) as exc:
                raise LLMUnavailable("The connection to the assistant was interrupted") from exc


def get_llm() -> LLMClient:
    """FastAPI dependency. Tests replace it with a fake model."""
    return OllamaClient(settings.ollama_url, settings.ollama_model, settings.ollama_num_ctx)
