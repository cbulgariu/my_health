"""Treatment business logic. No FastAPI imports."""

import uuid
from datetime import date, datetime, timezone
from typing import BinaryIO

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DbSession

from app.models import Treatment, TreatmentFile, User
from app.schemas.treatments import TreatmentCreate, TreatmentStatus, TreatmentUpdate
from app.services.documents import like_pattern, store_pdf
from app.services.storage import FileStorage
from app.services.text_extraction import index_pdf

# How many prescription files one treatment can have. The schema and the API handle a list,
# so changing this number is all it takes.
MAX_FILES_PER_TREATMENT = 10


class TreatmentNotFound(Exception):
    pass


class InvalidTreatment(Exception):
    """The change is not allowed. The message is safe to show the user."""


class TreatmentFileLimit(Exception):
    pass


def create_treatment(db: DbSession, user: User, data: TreatmentCreate) -> Treatment:
    treatment = Treatment(user_id=user.id, **data.model_dump())  # user_id: always the session user
    db.add(treatment)
    db.commit()
    return treatment


def get_owned_treatment(db: DbSession, user: User, treatment_id: uuid.UUID) -> Treatment:
    """Ownership lives in the query: someone else's treatment is simply 'not found'."""
    treatment = db.scalar(
        select(Treatment).where(Treatment.id == treatment_id, Treatment.user_id == user.id)
    )
    if treatment is None:
        raise TreatmentNotFound
    return treatment


def list_treatments(
    db: DbSession,
    user: User,
    status: TreatmentStatus | None = None,
    search: str | None = None,
    on: date | None = None,
) -> list[Treatment]:
    query = select(Treatment).where(Treatment.user_id == user.id)
    today = datetime.now(timezone.utc).date()
    if status == TreatmentStatus.ONGOING:
        query = query.where(or_(Treatment.end_date.is_(None), Treatment.end_date >= today))
    elif status == TreatmentStatus.COMPLETED:
        query = query.where(Treatment.end_date < today)
    if on is not None:  # "what was I taking on this date?"
        query = query.where(
            Treatment.start_date <= on, or_(Treatment.end_date.is_(None), Treatment.end_date >= on)
        )
    if search and search.strip():
        pattern = like_pattern(search.strip())
        query = query.where(
            or_(
                *(
                    column.ilike(pattern, escape="\\")
                    for column in (
                        Treatment.name,
                        Treatment.reason,
                        Treatment.dose,
                        Treatment.doctor,
                        Treatment.facility,
                        Treatment.notes,
                    )
                )
            )
        )
    return list(db.scalars(query.order_by(Treatment.start_date.desc(), Treatment.created_at.desc())))


def update_treatment(
    db: DbSession, user: User, treatment_id: uuid.UUID, data: TreatmentUpdate
) -> Treatment:
    treatment = get_owned_treatment(db, user, treatment_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(treatment, field, value)
    # The schema checks start/end when both are sent; here we check the combination with
    # what is already stored (e.g. only the end date is edited).
    if treatment.end_date is not None and treatment.end_date < treatment.start_date:
        db.rollback()
        raise InvalidTreatment("End date cannot be before the start date")
    db.commit()
    return treatment


# ---- prescription files ----

def add_file(
    db: DbSession,
    storage: FileStorage,
    user: User,
    treatment_id: uuid.UUID,
    filename: str | None,
    content_type: str | None,
    file: BinaryIO,
) -> Treatment:
    treatment = get_owned_treatment(db, user, treatment_id)
    if len(treatment.files) >= MAX_FILES_PER_TREATMENT:
        raise TreatmentFileLimit
    stored = store_pdf(storage, filename, content_type, file)  # same checks as documents
    prescription = TreatmentFile(
        treatment_id=treatment.id,
        user_id=user.id,
        original_filename=stored.original_filename,
        storage_key=stored.storage_key,
        content_type="application/pdf",
        size_bytes=stored.size_bytes,
        content_sha256=stored.content_sha256,
    )
    db.add(prescription)
    try:
        db.flush()
        prescription.has_text = index_pdf(
            db, storage, stored.storage_key, user.id, treatment_file_id=prescription.id
        )
        db.commit()
    except BaseException:
        db.rollback()
        storage.delete(stored.storage_key)  # no orphan file without a database row
        raise
    db.refresh(treatment)
    return treatment


def get_owned_file(
    db: DbSession, user: User, treatment_id: uuid.UUID, file_id: uuid.UUID
) -> TreatmentFile:
    file = db.scalar(
        select(TreatmentFile).where(
            TreatmentFile.id == file_id,
            TreatmentFile.treatment_id == treatment_id,
            TreatmentFile.user_id == user.id,
        )
    )
    if file is None:
        raise TreatmentNotFound
    return file


def remove_file(
    db: DbSession, storage: FileStorage, user: User, treatment_id: uuid.UUID, file_id: uuid.UUID
) -> None:
    """Detach a prescription (e.g. the wrong file was attached), then delete the stored file."""
    file = get_owned_file(db, user, treatment_id, file_id)
    storage_key = file.storage_key
    db.delete(file)
    db.commit()
    storage.delete(storage_key)  # after the commit: a failure here only leaves an unused file
