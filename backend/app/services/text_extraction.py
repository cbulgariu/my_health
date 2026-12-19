"""Turn the text inside a PDF into searchable chunks (for the personal assistant).

Only PDFs that contain real text are supported. A scanned page is just a picture: there is
nothing to read without OCR, so such a file is saved normally and flagged `has_text = False`.

Extraction must never break an upload: any problem with the PDF just means "no text".
"""

import logging
import re
import uuid
from typing import BinaryIO

from pypdf import PdfReader
from sqlalchemy.orm import Session as DbSession

from app.models import DocumentChunk
from app.services.storage import FileStorage

log = logging.getLogger(__name__)

MAX_PAGES = 200  # a hostile or huge PDF cannot make an upload run for minutes
MAX_CHARS = 500_000  # about 250 pages of dense text
CHUNK_CHARS = 1500  # roughly 250 words: small enough to send several to a model


def _page_text(page) -> str:
    """Text of one page, keeping each table row together.

    The default mode of pypdf glued columns in the wrong order ("185LDH (LACTAT ...) U/L", the
    value before the name, so searching "LDH" found nothing). The "layout" mode keeps the row
    as it looks on the page ("LDH (LACTAT ...)   185   U/L") but pads columns with long runs of
    spaces, which we squeeze.
    """
    try:
        text = page.extract_text(extraction_mode="layout") or ""
    except Exception:  # noqa: BLE001 - layout mode can fail on odd pages: fall back to the plain mode
        text = page.extract_text() or ""
    return re.sub(r"[ \t]+", " ", text)


def extract_text(file: BinaryIO) -> str:
    """All the text of the PDF, page by page. Returns "" if there is none or it cannot be read."""
    try:
        reader = PdfReader(file)
        if reader.is_encrypted:
            return ""
        parts: list[str] = []
        total = 0
        for page in reader.pages[:MAX_PAGES]:
            text = _page_text(page).strip()
            if text:
                parts.append(text)
                total += len(text)
            if total >= MAX_CHARS:
                break
        return "\n".join(parts)[:MAX_CHARS]
    except Exception:  # noqa: BLE001 - a broken PDF is not an error for the user
        log.warning("Could not extract text from a PDF", exc_info=True)
        return ""


def split_into_chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Cut the text into pieces of about `size` characters, breaking between lines.

    Lab reports are lines like "TGO 25 U/L (10-40)", so keeping whole lines together keeps a
    value next to its name and range. A single line longer than `size` is cut hard.
    """
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        while len(line) > size:  # very long line: cut it
            if current:
                chunks.append("\n".join(current))
                current, length = [], 0
            chunks.append(line[:size])
            line = line[size:]
        if length + len(line) + 1 > size and current:
            chunks.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


def index_pdf(
    db: DbSession,
    storage: FileStorage,
    storage_key: str,
    user_id: uuid.UUID,
    document_id: uuid.UUID | None = None,
    treatment_file_id: uuid.UUID | None = None,
) -> bool:
    """Read the stored PDF and add its chunks to the session (the caller commits).

    Returns whether any text was found. Existing chunks of the same file are replaced, so this
    is safe to run again.
    """
    with storage.open(storage_key) as f:
        chunks = split_into_chunks(extract_text(f))

    source = {"document_id": document_id, "treatment_file_id": treatment_file_id}
    db.query(DocumentChunk).filter_by(**source).delete()
    db.add_all(
        DocumentChunk(user_id=user_id, chunk_index=i, content=text, **source)
        for i, text in enumerate(chunks)
    )
    return bool(chunks)
