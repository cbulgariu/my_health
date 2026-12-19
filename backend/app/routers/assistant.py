import json
import threading
from collections.abc import Iterator
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import User
from app.schemas.assistant import ChatRequest
from app.services import assistant as assistant_service
from app.services.llm import LLMClient, LLMUnavailable, get_llm

router = APIRouter(prefix="/api/assistant", tags=["assistant"], dependencies=[Depends(require_csrf)])

# One local model on one CPU: answer one question at a time instead of making everyone crawl.
_busy = threading.Lock()


def _line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str) + "\n"


def _stream(db: DbSession, user: User, history: list[dict], llm: LLMClient) -> Iterator[str]:
    """One JSON object per line (NDJSON): {"type": "token"|"status"|"sources"|"error"|"done", ...}."""
    # Taken here, not in the endpoint: a stream that never starts must never hold the lock.
    if not _busy.acquire(blocking=False):
        yield _line({"type": "error", "text": "The assistant is busy. Try again in a moment."})
        return
    try:
        for event in assistant_service.answer(db, user, history, llm, date.today()):
            if event.kind == "sources":
                yield _line({"type": "sources", "items": [asdict(s) for s in event.sources]})
            else:
                yield _line({"type": event.kind, "text": event.text})
    except LLMUnavailable as exc:
        yield _line({"type": "error", "text": str(exc)})
    except Exception:  # noqa: BLE001 - never leak internals into the chat
        yield _line({"type": "error", "text": "Something went wrong while answering"})
    finally:
        _busy.release()


@router.post("/chat")
def chat(
    body: ChatRequest,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
) -> StreamingResponse:
    history = [m.model_dump() for m in body.messages]
    return StreamingResponse(_stream(db, user, history, llm), media_type="application/x-ndjson")
