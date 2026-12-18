import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import DocumentCategory


class DocumentOut(BaseModel):
    """What the API shows about a document. Note what is NOT here: storage_key, hash, user_id."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    category: DocumentCategory
    created_at: datetime  # upload date
    size_bytes: int
