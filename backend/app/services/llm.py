"""The language model behind the assistant.

Services talk to the small `LLMClient` interface, like `FileStorage` for files. The implementation
is in online_llm.py. Messages use our own format ({"role", "content", "tool_calls"...}), which
each client converts to what its provider expects.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol


class LLMUnavailable(Exception):
    """The model cannot be reached or refuses to answer. The message is safe to show the user."""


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
