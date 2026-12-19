import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class DocumentCategory(str, enum.Enum):
    LAB_TEST = "lab_test"
    CONSULTATION = "consultation"
    IMAGING = "imaging"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Stored lowercase (the auth service must normalize before saving).
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # NULL for users who only sign in with Google.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = _created_at()


class AuthIdentity(Base):
    """Links a user to an external identity, e.g. Google's stable `sub`."""

    __tablename__ = "auth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_subject"),
        # One identity per provider per user (e.g. at most one Google account).
        UniqueConstraint("user_id", "provider", name="uq_auth_identities_user_provider"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    provider_subject: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = _created_at()


class Session(Base):
    """Server-side login session. Only a hash of the cookie token is stored."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[DocumentCategory] = mapped_column(
        Enum(
            DocumentCategory,
            native_enum=False,  # VARCHAR + CHECK constraint, easy to migrate
            create_constraint=True,
            values_callable=lambda e: [m.value for m in e],
            length=32,
        )
    )
    # What the user tells us about the document (this is what makes it easy to find later).
    title: Mapped[str] = mapped_column(String(200))
    document_date: Mapped[date] = mapped_column(Date)  # when the test/visit happened, not the upload date
    facility: Mapped[str | None] = mapped_column(String(200))  # clinic or laboratory
    doctor: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    original_filename: Mapped[str] = mapped_column(String(255))
    # UUID-based name of the file inside the storage backend (never the user's filename).
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_sha256: Mapped[str] = mapped_column(String(64))
    # True when readable text was found in the PDF (a scanned image has none). See text_extraction.
    has_text: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()


class Treatment(Base):
    """A treatment the user took (medication, therapy...), with its dates and prescription."""

    __tablename__ = "treatments"
    __table_args__ = (
        CheckConstraint(
            "end_date IS NULL OR end_date >= start_date", name="ck_treatments_end_after_start"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)  # NULL = still ongoing
    reason: Mapped[str | None] = mapped_column(String(200))  # what it was for
    dose: Mapped[str | None] = mapped_column(String(200))  # dose and frequency, free text
    doctor: Mapped[str | None] = mapped_column(String(200))
    facility: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    had_side_effects: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()

    # Loaded together with the treatment (one extra query for all rows, not one per row).
    files: Mapped[list["TreatmentFile"]] = relationship(
        lazy="selectin", order_by="TreatmentFile.created_at"
    )


class TreatmentFile(Base):
    """A prescription PDF attached to a treatment. A separate table so that allowing several
    files per treatment later is a one-line change in the service, not a migration."""

    __tablename__ = "treatment_files"

    id: Mapped[uuid.UUID] = _uuid_pk()
    treatment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("treatments.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_sha256: Mapped[str] = mapped_column(String(64))
    has_text: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()


class DocumentChunk(Base):
    """A piece of the text extracted from one PDF. The assistant searches these, not the PDFs.

    Exactly one of document_id / treatment_file_id is set. user_id is repeated here so every
    search can filter by owner directly, without joining.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint(
            "(document_id IS NULL) <> (treatment_file_id IS NULL)", name="ck_chunks_one_source"
        ),
        # Full-text index; the search query must use this exact expression (services/search.py).
        Index(
            "ix_document_chunks_fts",
            text("to_tsvector('ro_unaccent'::regconfig, replace(content, '/', ' '))"),
            postgresql_using="gin",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    treatment_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("treatment_files.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)  # order inside the PDF, from 0
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
