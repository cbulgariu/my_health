import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StringConstraints,
    model_validator,
)

from app.models import DocumentCategory


def _not_in_the_future(value: date) -> date:
    # One day of slack: the user's local "today" can be a day ahead of the server's UTC date.
    if value > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("Document date cannot be in the future")
    return value


def _blank_to_none(value):
    """"  " and "" mean "nothing entered": store NULL instead of an empty string."""
    return (value.strip() or None) if isinstance(value, str) else value


# Reusable field types. `Annotated` attaches validation rules to a plain type.
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
DocumentDate = Annotated[date, AfterValidator(_not_in_the_future)]
ShortText = Annotated[
    Annotated[str, StringConstraints(max_length=200)] | None, BeforeValidator(_blank_to_none)
]
Notes = Annotated[
    Annotated[str, StringConstraints(max_length=2000)] | None, BeforeValidator(_blank_to_none)
]


class DocumentMetadata(BaseModel):
    """What the user tells us when uploading. title and document_date are required."""

    title: Title
    document_date: DocumentDate
    facility: ShortText = None  # clinic or laboratory
    doctor: ShortText = None
    notes: Notes = None


class DocumentUpdate(BaseModel):
    """PATCH body: every field is optional, and only the fields actually sent are changed."""

    # extra="forbid": sending e.g. user_id or storage_key is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    document_date: DocumentDate | None = None
    facility: ShortText = None
    doctor: ShortText = None
    notes: Notes = None

    @model_validator(mode="after")
    def required_fields_cannot_be_cleared(self):
        # null means "clear it" for the optional fields, but title/date must always have a value.
        for name in ("title", "document_date"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty")
        return self


class DocumentOut(BaseModel):
    """What the API shows about a document. Note what is NOT here: storage_key, hash, user_id."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    document_date: date
    facility: str | None
    doctor: str | None
    notes: str | None
    original_filename: str
    category: DocumentCategory
    created_at: datetime  # upload date
    size_bytes: int
    has_text: bool  # False = no readable text (e.g. a scan), so the assistant cannot use it
