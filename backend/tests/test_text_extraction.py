import io

from sqlalchemy import func, select

from app.models import Document, DocumentChunk
from app.services.text_extraction import MAX_PAGES, extract_text, index_pdf, split_into_chunks
from tests.test_documents import PDF, register, upload


def text_pdf(*lines: str) -> bytes:
    """A tiny but real one-page PDF with the given lines of text (pypdf rebuilds the xref)."""
    content = "BT /F1 12 Tf 14 TL 72 700 Td " + " T* ".join(f"({ln}) Tj" for ln in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    for i, body in enumerate(objects, 1):
        out += f"{i} 0 obj\n{body}\nendobj\n"
    return (out + "trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n0\n%%EOF").encode()


LAB = text_pdf("TGO 25 U/L (10-40)", "TGP 31 U/L (10-45)")


def test_extract_text_reads_a_real_pdf():
    text = extract_text(io.BytesIO(LAB))
    assert "TGO 25 U/L" in text and "TGP 31 U/L" in text


def test_unreadable_or_empty_pdf_gives_no_text_and_no_error():
    assert extract_text(io.BytesIO(PDF)) == ""  # looks like a PDF but is not parseable
    assert extract_text(io.BytesIO(b"%PDF-1.4\n")) == ""
    assert extract_text(io.BytesIO(text_pdf())) == ""  # a page without any text (like a scan)


def test_chunks_keep_lines_together_and_respect_the_size():
    text = "\n".join(f"Value {i} = {i * 3} U/L" for i in range(200))
    chunks = split_into_chunks(text, size=300)
    assert len(chunks) > 5 and all(len(c) <= 300 for c in chunks)
    assert "\n".join(chunks) == text  # nothing lost, order kept
    assert split_into_chunks("x" * 700, size=300) == ["x" * 300, "x" * 300, "x" * 100]
    assert split_into_chunks("  \n\n ") == []


def test_page_limit_is_in_force():
    assert MAX_PAGES == 200  # protects uploads from huge PDFs; change on purpose only


def test_upload_stores_chunks_and_flags_has_text(client, storage, db):
    h = register(client)
    doc = upload(client, h, content=LAB).json()
    assert doc["has_text"] is True
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc["id"])).all()
    assert len(chunks) == 1 and "TGO 25 U/L" in chunks[0].content
    assert chunks[0].user_id == db.get(Document, doc["id"]).user_id  # owner copied to the chunk


def test_pdf_without_text_is_still_saved_but_flagged(client, storage, db):
    h = register(client)
    r = upload(client, h, content=PDF)  # the fake PDF used by the other tests
    assert r.status_code == 201 and r.json()["has_text"] is False
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 0
    assert len(list(storage.root.iterdir())) == 1  # file kept


def test_prescription_text_is_indexed_and_removed_with_the_file(client, storage, db):
    h = register(client)
    t = client.post("/api/treatments", json={"name": "X", "start_date": "2026-03-01"}, headers=h).json()
    r = client.post(
        f"/api/treatments/{t['id']}/files",
        files={"file": ("rx.pdf", text_pdf("Amoxicillin 500 mg"), "application/pdf")},
        headers=h,
    )
    f = r.json()["files"][0]
    assert f["has_text"] is True
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 1
    assert client.delete(f"/api/treatments/{t['id']}/files/{f['id']}", headers=h).status_code == 204
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 0  # cascade


def test_index_pdf_twice_replaces_chunks(client, storage, db):
    h = register(client)
    doc = upload(client, h, content=LAB).json()
    row = db.get(Document, doc["id"])
    index_pdf(db, storage, row.storage_key, row.user_id, document_id=row.id)
    db.commit()
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 1


def test_chunk_must_have_exactly_one_source(db, client):
    import pytest
    from sqlalchemy.exc import IntegrityError

    h = register(client)
    doc = upload(client, h, content=LAB).json()
    user_id = db.get(Document, doc["id"]).user_id
    db.add(DocumentChunk(user_id=user_id, chunk_index=0, content="orphan"))  # no source at all
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_a_table_row_stays_on_one_line_and_column_gaps_are_squeezed():
    """The "layout" mode pads columns with long runs of spaces; we squeeze them to one.

    (The value-before-name problem of the plain mode, "185LDH", was checked on a real lab
    report; a hand-made PDF does not reproduce it reliably, so it is not tested here.)
    """
    content = "BT /F1 12 Tf 1 0 0 1 72 700 Tm (LDH) Tj 1 0 0 1 400 700 Tm (185) Tj 1 0 0 1 460 700 Tm (U/L) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n" + "".join(f"{i} 0 obj\n{b}\nendobj\n" for i, b in enumerate(objects, 1))
    pdf = (out + "trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n0\n%%EOF").encode()
    text = extract_text(io.BytesIO(pdf))
    assert "LDH 185 U/L" in text
    assert "  " not in text
