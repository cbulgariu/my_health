import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.downloads import pdf_download
from app.models import User
from app.schemas.treatments import TreatmentCreate, TreatmentOut, TreatmentStatus, TreatmentUpdate
from app.services import documents as documents_service
from app.services import treatments as treatments_service
from app.services.storage import FileStorage, get_storage

# Same protection as documents: login required, and a CSRF token for every write.
router = APIRouter(prefix="/api/treatments", tags=["treatments"], dependencies=[Depends(require_csrf)])

NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Treatment not found")


@router.post("", response_model=TreatmentOut, status_code=status.HTTP_201_CREATED)
def create(
    data: TreatmentCreate,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return treatments_service.create_treatment(db, user, data)


@router.get("", response_model=list[TreatmentOut])
def list_treatments(
    status_: TreatmentStatus | None = Query(None, alias="status"),  # ?status=ongoing
    q: str | None = Query(None, max_length=100),  # ?q=amoxicillin
    on: date | None = None,  # ?on=2026-03-05  ->  what was I taking that day?
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return treatments_service.list_treatments(db, user, status_, q, on)


@router.get("/{treatment_id}", response_model=TreatmentOut)
def get_one(
    treatment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    try:
        return treatments_service.get_owned_treatment(db, user, treatment_id)
    except treatments_service.TreatmentNotFound:
        raise NOT_FOUND


@router.patch("/{treatment_id}", response_model=TreatmentOut)
def update(
    treatment_id: uuid.UUID,
    data: TreatmentUpdate,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    try:
        return treatments_service.update_treatment(db, user, treatment_id, data)
    except treatments_service.TreatmentNotFound:
        raise NOT_FOUND
    except treatments_service.InvalidTreatment as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


# ---- prescription files ----

@router.post("/{treatment_id}/files", response_model=TreatmentOut, status_code=status.HTTP_201_CREATED)
def add_file(
    treatment_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    try:
        return treatments_service.add_file(
            db, storage, user, treatment_id, file.filename, file.content_type, file.file
        )
    except treatments_service.TreatmentNotFound:
        raise NOT_FOUND
    except treatments_service.TreatmentFileLimit:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"A treatment can have at most {treatments_service.MAX_FILES_PER_TREATMENT} files. "
            "Remove one first.",
        )
    except documents_service.InvalidDocument as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except documents_service.DocumentTooLarge:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File is too large")


def _owned_file_pdf(
    treatment_id: uuid.UUID, file_id: uuid.UUID, user: User, db: DbSession, storage: FileStorage, inline: bool
):
    try:
        file = treatments_service.get_owned_file(db, user, treatment_id, file_id)
    except treatments_service.TreatmentNotFound:
        raise NOT_FOUND
    return pdf_download(storage, file.storage_key, file.original_filename, file.size_bytes, inline)


@router.get("/{treatment_id}/files/{file_id}/download")
def download_file(
    treatment_id: uuid.UUID,
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    return _owned_file_pdf(treatment_id, file_id, user, db, storage, inline=False)


@router.get("/{treatment_id}/files/{file_id}/view")
def view_file(
    treatment_id: uuid.UUID,
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    """Same file as /download, shown in the browser's PDF viewer."""
    return _owned_file_pdf(treatment_id, file_id, user, db, storage, inline=True)


@router.delete("/{treatment_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_file(
    treatment_id: uuid.UUID,
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_storage),
):
    try:
        treatments_service.remove_file(db, storage, user, treatment_id, file_id)
    except treatments_service.TreatmentNotFound:
        raise NOT_FOUND
