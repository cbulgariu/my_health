import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.downloads import pdf_download
from app.deps import get_current_user, require_csrf
from app.models import DocumentCategory, User
from app.schemas.documents import DocumentMetadata, DocumentOut, DocumentUpdate
from app.services import documents as documents_service
from app.services.storage import FileStorage, get_storage

# One line protects the whole router:
#  - require_csrf needs a valid session (401 otherwise) and, for POST, a matching CSRF token.
router = APIRouter(prefix="/api/documents", tags=["documents"], dependencies=[Depends(require_csrf)])


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload(
    category: DocumentCategory = Form(...),  # an invalid value is rejected with 422 automatically
    title: str = Form(...),
    document_date: date = Form(...),  # "2026-03-05"; a malformed date is a 422
    facility: str | None = Form(None),
    doctor: str | None = Form(None),
    notes: str | None = Form(None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    # The multipart form arrives as separate fields; DocumentMetadata applies our rules to them
    # (trimming, lengths, no future date) and a failure becomes the usual 422 response.
    try:
        metadata = DocumentMetadata(
            title=title, document_date=document_date, facility=facility, doctor=doctor, notes=notes
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors())
    try:
        return documents_service.upload_document(
            db, storage, user, category, metadata, file.filename, file.content_type, file.file
        )
    except documents_service.InvalidDocument as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except documents_service.DocumentTooLarge:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File is too large")


@router.get("", response_model=list[DocumentOut])
def list_documents(
    category: DocumentCategory | None = None,  # optional filter: /api/documents?category=imaging
    q: str | None = Query(None, max_length=100),  # optional text search: ?q=mri
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return documents_service.list_documents(db, user, category, q)


@router.patch("/{document_id}", response_model=DocumentOut)
def update(
    document_id: uuid.UUID,
    data: DocumentUpdate,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    try:
        return documents_service.update_document(db, user, document_id, data)
    except documents_service.DocumentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")


def _owned_pdf(document_id: uuid.UUID, user: User, db: DbSession, storage: FileStorage, inline: bool):
    try:
        document = documents_service.get_owned_document(db, user, document_id)
    except documents_service.DocumentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return pdf_download(
        storage, document.storage_key, document.original_filename, document.size_bytes, inline
    )


@router.get("/{document_id}/download")
def download(
    document_id: uuid.UUID,  # a malformed id is rejected with 422 before our code runs
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    return _owned_pdf(document_id, user, db, storage, inline=False)


@router.get("/{document_id}/view")
def view(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    """Same file as /download, but shown in the browser's PDF viewer (opened in a new tab)."""
    return _owned_pdf(document_id, user, db, storage, inline=True)
