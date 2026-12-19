from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import User
from app.schemas.search import SearchHitOut
from app.services import search as search_service

# Read-only (GET), but require_csrf also makes sure there is a valid session (401 otherwise).
router = APIRouter(prefix="/api/search", tags=["search"], dependencies=[Depends(require_csrf)])


@router.get("", response_model=list[SearchHitOut])
def search(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=search_service.MAX_LIMIT)] = 8,
    sort: search_service.SortBy = "relevance",
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[search_service.SearchHit]:
    """Find the pieces of the user's own PDFs that match the words of `q`."""
    return search_service.search_chunks(db, user, q, limit, sort)
