import asyncio
import json
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import User
from app.schemas.assistant import ChatRequest
from app.services import assistant as assistant_service
from app.services.llm import LLMClient, LLMUnavailable
from app.services.llm_select import get_llm

router = APIRouter(prefix="/api/assistant", tags=["assistant"], dependencies=[Depends(require_csrf)])

# One local model on one CPU: answer one question at a time instead of making everyone crawl.
_busy = threading.Lock()


def _line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str) + "\n"


def _events(db: DbSession, user: User, history: list[dict], llm: LLMClient) -> Iterator[str]:
    """One JSON object per line (NDJSON): {"type": "token"|"status"|"sources"|"error"|"done", ...}."""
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


_DONE = object()
MAX_WAIT_SECONDS = 120  # how long a question waits for the previous answer before giving up
POLL_SECONDS = 1.0  # how often a waiting question checks the lock (and pings the browser)
PING_SECONDS = 2.0  # while the model is busy: a tiny line this often, see below


async def _stream(db: DbSession, user: User, history: list[dict], llm: LLMClient) -> AsyncIterator[str]:
    """Run the agent in a worker thread, one line at a time, holding the "one question" lock.

    Why it looks like this (a real bug, "busy" forever after a refresh): the server notices that
    the browser has left only when it *sends* something. While the model thinks nothing is sent,
    so a plain generator kept the lock until the model's next word. Now:
    - a "ping" line goes out every PING_SECONDS, so a gone browser is noticed within seconds, the
      function is cancelled and the `finally` frees the lock;
    - a question that finds the lock taken waits its turn (with pings) instead of failing.
    """
    waited = 0.0
    # Taken here, not in the endpoint: a stream that never starts must never hold the lock.
    while not _busy.acquire(blocking=False):
        if waited >= MAX_WAIT_SECONDS:
            yield _line({"type": "error", "text": "The assistant is busy. Try again in a moment."})
            return
        yield _line({"type": "status", "text": "Aștept să se termine răspunsul anterior…"})
        await asyncio.sleep(POLL_SECONDS)
        waited += POLL_SECONDS
    events = _events(db, user, history, llm)
    try:
        while True:
            step = asyncio.ensure_future(run_in_threadpool(next, events, _DONE))
            while not (await asyncio.wait({step}, timeout=PING_SECONDS))[0]:
                yield _line({"type": "ping"})
            line = step.result()
            if line is _DONE:
                break
            yield line
    finally:
        _busy.release()
        # `events` is not closed here: a worker thread may still be inside next(). When it
        # returns, nothing references `events` any more, so Python closes it and drops the model call.


@router.get("/mode")
def mode() -> dict[str, str]:
    """Which model answers ("local" or "online"), so the page can tell the user the truth."""
    return {"mode": settings.llm_mode}


@router.post("/chat")
def chat(
    body: ChatRequest,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
) -> StreamingResponse:
    history = [m.model_dump() for m in body.messages]
    return StreamingResponse(_stream(db, user, history, llm), media_type="application/x-ndjson")
