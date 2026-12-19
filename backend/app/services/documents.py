"""Document business logic: validation, saving, listing, ownership. No FastAPI imports."""

import hashlib
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePath
from typing import BinaryIO

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.models import Document, DocumentCategory, User
from app.schemas.documents import DocumentMetadata, DocumentUpdate
from app.services.storage import FileStorage
from app.services.text_extraction import index_pdf

CHUNK_SIZE = 64 * 1024
PDF_MAGIC = b"%PDF-"  # every real PDF starts with these bytes


class InvalidDocument(Exception):
    """The upload is not an acceptable PDF. The message is safe to show the user."""


class DocumentTooLarge(Exception):
    pass


class DocumentNotFound(Exception):
    pass


def clean_filename(name: str | None) -> str:
    """Make the user's filename safe to store and show: no folders, no control characters."""
    name = (name or "").replace("\\", "/")  # treat Windows separators like Unix ones
    name = PurePath(name).name  # "../../etc/x.pdf" -> "x.pdf"
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if len(name) > 255:  # keep the ".pdf" ending when shortening
        name = name[: 255 - 4] + ".pdf"
    return name


def _checked_chunks(file: BinaryIO, hasher, counter: dict) -> Iterator[bytes]:
    """Read the upload piece by piece, validating as we go (so we never hold it all in memory).

    This is a generator: LocalFileStorage.save() pulls chunks from it and writes them. If it
    raises, the storage deletes the half-written file.
    """
    max_bytes = settings.max_upload_mb * 1024 * 1024
    while chunk := file.read(CHUNK_SIZE):
        if counter["size"] == 0 and not chunk.startswith(PDF_MAGIC):
            raise InvalidDocument("File content is not a PDF")
        counter["size"] += len(chunk)
        if counter["size"] > max_bytes:
            raise DocumentTooLarge
        hasher.update(chunk)
        yield chunk
    if counter["size"] == 0:
        raise InvalidDocument("File is empty")


@dataclass(frozen=True)
class StoredPdf:
    """A PDF that passed validation and was written to storage (not yet in the database)."""

    original_filename: str
    storage_key: str
    size_bytes: int
    content_sha256: str


def store_pdf(
    storage: FileStorage, filename: str | None, content_type: str | None, file: BinaryIO
) -> StoredPdf:
    """Validate an uploaded PDF and save it. Shared by documents and treatment prescriptions.

    The caller creates the database row and, if that fails, must delete the stored file.
    """
    original_filename = clean_filename(filename)
    if not original_filename.lower().endswith(".pdf"):
        raise InvalidDocument("Only .pdf files are accepted")
    if content_type != "application/pdf":
        raise InvalidDocument("Only application/pdf uploads are accepted")

    # The name on disk is random: the user's filename never touches the filesystem.
    storage_key = f"{uuid.uuid4().hex}.pdf"
    hasher, counter = hashlib.sha256(), {"size": 0}
    storage.save(storage_key, _checked_chunks(file, hasher, counter))
    return StoredPdf(original_filename, storage_key, counter["size"], hasher.hexdigest())


def upload_document(
    db: DbSession,
    storage: FileStorage,
    user: User,
    category: DocumentCategory,
    metadata: DocumentMetadata,
    filename: str | None,
    content_type: str | None,
    file: BinaryIO,
) -> Document:
    stored = store_pdf(storage, filename, content_type, file)
    document = Document(
        user_id=user.id,  # always the logged-in user, never a value sent by the client
        category=category,
        title=metadata.title,
        document_date=metadata.document_date,
        facility=metadata.facility,
        doctor=metadata.doctor,
        notes=metadata.notes,
        original_filename=stored.original_filename,
        storage_key=stored.storage_key,
        content_type="application/pdf",
        size_bytes=stored.size_bytes,
        content_sha256=stored.content_sha256,
    )
    db.add(document)
    try:
        db.flush()  # gives the document its id
        # Same transaction: the document and its text chunks are saved together or not at all.
        document.has_text = index_pdf(db, storage, stored.storage_key, user.id, document_id=document.id)
        db.commit()
    except BaseException:
        db.rollback()
        storage.delete(stored.storage_key)  # don't leave an orphan file without a database row
        raise
    return document


def like_pattern(text: str) -> str:
    """Turn user text into a LIKE pattern. % and _ are wildcards in SQL, so escape them."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_documents(
    db: DbSession, user: User, category: DocumentCategory | None, search: str | None = None
) -> list[Document]:
    query = select(Document).where(Document.user_id == user.id)
    if category is not None:
        query = query.where(Document.category == category)
    if search and search.strip():
        pattern = like_pattern(search.strip())
        # ILIKE = case-insensitive LIKE (PostgreSQL). Search every text field the user can see.
        query = query.where(
            or_(
                *(
                    column.ilike(pattern, escape="\\")
                    for column in (
                        Document.title,
                        Document.facility,
                        Document.doctor,
                        Document.notes,
                        Document.original_filename,
                    )
                )
            )
        )
    # Newest *document* first (the date on the paper), then newest upload as a tie-breaker.
    return list(db.scalars(query.order_by(Document.document_date.desc(), Document.created_at.desc())))


def update_document(
    db: DbSession, user: User, document_id: uuid.UUID, data: DocumentUpdate
) -> Document:
    """Edit the descriptive fields only. The PDF, its name, size and hash never change."""
    document = get_owned_document(db, user, document_id)
    # exclude_unset: only fields present in the request body. An explicit null clears a field.
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(document, field, value)
    db.commit()
    return document


def get_owned_document(db: DbSession, user: User, document_id: uuid.UUID) -> Document:
    """The ownership check lives in the query itself: someone else's document is simply not found.

    Returning "not found" (404) instead of "forbidden" (403) also hides that the id exists.
    """
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if document is None:
        raise DocumentNotFound
    return document
