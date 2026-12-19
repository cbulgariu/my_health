"""One-off: read the text of PDFs uploaded before text extraction existed.

Run:  docker compose exec -T backend python -m app.scripts.extract_text
Safe to run again: it only touches files that have no chunks yet.

After the extraction itself changes (for example the move to the "layout" mode), re-read
everything, replacing the old chunks:
      docker compose exec -T backend python -m app.scripts.extract_text --all
"""

import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Document, DocumentChunk, TreatmentFile
from app.services.storage import get_storage
from app.services.text_extraction import index_pdf


def main() -> None:
    storage = get_storage()
    done = skipped = 0
    with SessionLocal() as db:
        redo_all = "--all" in sys.argv
        indexed_docs = set() if redo_all else set(db.scalars(select(DocumentChunk.document_id).distinct()))
        indexed_rx = set() if redo_all else set(db.scalars(select(DocumentChunk.treatment_file_id).distinct()))
        for doc in db.scalars(select(Document)):
            if doc.id in indexed_docs:
                continue
            try:
                doc.has_text = index_pdf(db, storage, doc.storage_key, doc.user_id, document_id=doc.id)
                done += 1
            except FileNotFoundError:
                skipped += 1
        for rx in db.scalars(select(TreatmentFile)):
            if rx.id in indexed_rx:
                continue
            try:
                rx.has_text = index_pdf(db, storage, rx.storage_key, rx.user_id, treatment_file_id=rx.id)
                done += 1
            except FileNotFoundError:
                skipped += 1
        db.commit()
    print(f"Processed {done} file(s); {skipped} missing on disk.")


if __name__ == "__main__":
    main()
