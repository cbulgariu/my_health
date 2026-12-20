"""Pick the language model from LLM_MODE in .env (the only place that knows about the modes)."""

from collections.abc import Iterator

from fastapi import Depends

from app.config import settings
from app.deps import get_current_user
from app.models import User
from app.services.llm import LLMClient, LLMUnavailable, OllamaClient, TokenDelta, ToolCall
from app.services.online_llm import OnlineClient
from app.services.privacy import Redactor, names_from_email


class _Unavailable:
    """A model that explains in the chat why it cannot answer (a wrong setting is not a crash)."""

    def __init__(self, message: str) -> None:
        self.message = message

    def chat(self, messages: list[dict], tools: list[dict]) -> Iterator[TokenDelta | ToolCall]:
        raise LLMUnavailable(self.message)
        yield  # pragma: no cover - makes this a generator, like the real clients


def get_llm(user: User = Depends(get_current_user)) -> LLMClient:
    """FastAPI dependency. Tests replace it with a fake model."""
    if settings.llm_mode == "online":
        if not (settings.online_llm_url and settings.online_llm_api_key and settings.online_llm_model):
            return _Unavailable("Online mode needs ONLINE_LLM_URL, ONLINE_LLM_API_KEY and ONLINE_LLM_MODEL in .env")
        # The name hints taken from the account email are used only here, on this computer.
        redactor = Redactor(
            names=[*settings.anon_name_list, *names_from_email(user.email)],
            terms=settings.anon_term_list,
            drop_doctors=settings.anon_doctors,
        )
        return OnlineClient(
            settings.online_llm_url, settings.online_llm_api_key, settings.online_llm_model, redactor
        )
    return OllamaClient(settings.ollama_url, settings.ollama_model, settings.ollama_num_ctx)
