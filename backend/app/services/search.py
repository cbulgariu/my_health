"""Search the extracted text of one user's PDFs. No FastAPI imports.

This is what the personal assistant will call. The owner filter is part of the query itself,
exactly like the document and treatment lookups: other people's text can never be returned.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session as DbSession

from app.models import Document, DocumentChunk, DocumentCategory, Treatment, TreatmentFile, User
from app.search_setup import SEARCH_CONFIG

MAX_TERMS = 12
MAX_LIMIT = 20
SortBy = Literal["relevance", "date"]

_CONFIG = literal_column(f"'{SEARCH_CONFIG}'::regconfig")


@dataclass(frozen=True)
class SearchHit:
    chunk_id: uuid.UUID
    content: str
    score: float
    source_type: Literal["document", "prescription"]
    source_id: uuid.UUID  # the document, or the treatment for a prescription
    title: str  # document title, or treatment name
    source_date: date  # document date, or treatment start date
    category: DocumentCategory | None  # documents only
    facility: str | None  # the clinic or laboratory the user entered, if any


def build_query(text: str) -> str:
    """Words from a free-text question, joined with OR ("a | b").

    Only letters and digits survive, so nothing the user types can act as a search operator
    (& | ! : * < >). OR (not AND) because a question like "last TGO value" has words that no
    single chunk contains; chunks matching more words rank higher anyway.
    """
    words = re.findall(r"[^\W_]+", text.lower())
    unique = list(dict.fromkeys(w for w in words if len(w) >= 2))
    return " | ".join(unique[:MAX_TERMS])


def search_chunks(
    db: DbSession, user: User, text: str, limit: int = 8, sort: SortBy = "relevance"
) -> list[SearchHit]:
    query_text = build_query(text)
    if not query_text:
        return []
    limit = max(1, min(limit, MAX_LIMIT))

    # Same expression as the index. Slashes become spaces because PostgreSQL treats "GOT/AST/TGO"
    # (and "U/L") as one "file path" word, so searching for TGO would never find it.
    vector = func.to_tsvector(_CONFIG, func.replace(DocumentChunk.content, "/", " "))
    ts_query = func.to_tsquery(_CONFIG, query_text)
    score = func.ts_rank_cd(vector, ts_query).label("score")
    source_date = func.coalesce(Document.document_date, Treatment.start_date).label("source_date")

    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.content,
            score,
            DocumentChunk.document_id,
            Document.title,
            Document.category,
            Treatment.id.label("treatment_id"),
            Treatment.name,
            func.coalesce(Document.facility, Treatment.facility).label("facility"),
            source_date,
        )
        .outerjoin(Document, Document.id == DocumentChunk.document_id)
        .outerjoin(TreatmentFile, TreatmentFile.id == DocumentChunk.treatment_file_id)
        .outerjoin(Treatment, Treatment.id == TreatmentFile.treatment_id)
        .where(DocumentChunk.user_id == user.id, vector.op("@@")(ts_query))
    )
    if sort == "date":  # "the latest value": newest source first, best match as tie-breaker
        stmt = stmt.order_by(source_date.desc(), score.desc(), DocumentChunk.chunk_index)
    else:
        stmt = stmt.order_by(score.desc(), source_date.desc(), DocumentChunk.chunk_index)

    hits = []
    for row in db.execute(stmt.limit(limit)):
        is_document = row.document_id is not None
        hits.append(
            SearchHit(
                chunk_id=row.id,
                content=row.content,
                score=float(row.score),
                source_type="document" if is_document else "prescription",
                source_id=row.document_id if is_document else row.treatment_id,
                title=row.title if is_document else row.name,
                source_date=row.source_date,
                category=row.category if is_document else None,
                facility=row.facility,
            )
        )
    return hits
