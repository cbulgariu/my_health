import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models import DocumentCategory


class SearchHitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: uuid.UUID
    content: str
    score: float
    source_type: Literal["document", "prescription"]
    source_id: uuid.UUID
    title: str
    source_date: date
    category: DocumentCategory | None
    facility: str | None
