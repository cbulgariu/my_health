import enum
import uuid
from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, computed_field, model_validator

from app.schemas.documents import DocumentDate, Notes, ShortText, Title

# Same rule as documents: a date, not in the future (with a day of timezone slack).
PastDate = DocumentDate


class TreatmentStatus(str, enum.Enum):
    ONGOING = "ongoing"
    COMPLETED = "completed"


def treatment_status(end_date: date | None) -> TreatmentStatus:
    """Not stored: worked out from the end date, so it can never be out of sync."""
    today = datetime.now(timezone.utc).date()
    return TreatmentStatus.ONGOING if end_date is None or end_date >= today else TreatmentStatus.COMPLETED


class TreatmentCreate(BaseModel):
    name: Title
    start_date: PastDate
    end_date: date | None = None  # may be in the future (a course that is still running)
    reason: ShortText = None
    dose: ShortText = None
    doctor: ShortText = None
    facility: ShortText = None
    notes: Notes = None
    had_side_effects: bool = False

    @model_validator(mode="after")
    def end_not_before_start(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("End date cannot be before the start date")
        return self


class TreatmentUpdate(BaseModel):
    """PATCH body: only the fields sent change; null clears an optional field."""

    model_config = ConfigDict(extra="forbid")

    name: Title | None = None
    start_date: PastDate | None = None
    end_date: date | None = None
    reason: ShortText = None
    dose: ShortText = None
    doctor: ShortText = None
    facility: ShortText = None
    notes: Notes = None
    had_side_effects: bool | None = None

    @model_validator(mode="after")
    def required_fields_cannot_be_cleared(self):
        for field in ("name", "start_date", "had_side_effects"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be empty")
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("End date cannot be before the start date")
        return self


class TreatmentFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    size_bytes: int
    has_text: bool
    created_at: datetime


class TreatmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    start_date: date
    end_date: date | None
    reason: str | None
    dose: str | None
    doctor: str | None
    facility: str | None
    notes: str | None
    had_side_effects: bool
    created_at: datetime
    files: list[TreatmentFileOut]

    @computed_field
    @property
    def status(self) -> TreatmentStatus:
        return treatment_status(self.end_date)
