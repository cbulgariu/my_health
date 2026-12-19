import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import Document
import io
from datetime import date

from app.models import DocumentCategory, User
from app.schemas.documents import DocumentMetadata
from app.services.documents import clean_filename, upload_document
from app.services.storage import LocalFileStorage

PASSWORD = "Abcdef1!"
PDF = b"%PDF-1.4\n%fake but valid-looking pdf body\n%%EOF"


def register(client, email="a@x.io") -> dict:
    """Create a user, log the client in, and return the headers needed for POST requests."""
    r = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def upload(
    client,
    headers,
    content=PDF,
    name="report.pdf",
    ctype="application/pdf",
    category="lab_test",
    **fields,
):
    """Upload with valid metadata by default; pass title=..., document_date=... etc. to override."""
    data = {"category": category, "title": "Blood test", "document_date": "2026-03-05", **fields}
    data = {k: v for k, v in data.items() if v is not None}  # None = leave the field out
    return client.post(
        "/api/documents",
        data=data,
        files={"file": (name, content, ctype)},
        headers=headers,
    )


def stored_files(storage) -> list:
    return list(storage.root.iterdir())


# ---- happy path ----

def test_upload_list_and_download_roundtrip(client, storage):
    h = register(client)
    r = upload(client, h, name="blood test.pdf")
    assert r.status_code == 201
    doc = r.json()
    assert doc["original_filename"] == "blood test.pdf"
    assert doc["category"] == "lab_test"
    assert doc["size_bytes"] == len(PDF)
    assert "storage_key" not in doc  # internal details are not exposed

    assert [d["id"] for d in client.get("/api/documents").json()] == [doc["id"]]

    d = client.get(f"/api/documents/{doc['id']}/download")
    assert d.status_code == 200
    assert d.content == PDF  # the original bytes are preserved exactly
    assert d.headers["content-disposition"].startswith("attachment;")
    assert d.headers["x-content-type-options"] == "nosniff"
    assert d.headers["content-type"] == "application/pdf"


def test_duplicate_pdfs_are_accepted(client, storage, db):
    h = register(client)
    assert upload(client, h).status_code == 201
    assert upload(client, h).status_code == 201
    assert db.scalar(select(func.count()).select_from(Document)) == 2
    assert len(stored_files(storage)) == 2


def test_list_filters_by_category(client):
    h = register(client)
    first = upload(client, h, category="imaging", name="mri.pdf").json()
    second = upload(client, h, category="lab_test", name="lab.pdf").json()
    both = {d["id"] for d in client.get("/api/documents").json()}
    assert both == {first["id"], second["id"]}
    only = client.get("/api/documents", params={"category": "imaging"}).json()
    assert [d["id"] for d in only] == [first["id"]]


# ---- authentication ----

def test_everything_requires_login(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents/00000000-0000-0000-0000-000000000000/download").status_code == 401
    assert upload(client, {"X-CSRF-Token": "x"}).status_code == 401


def test_upload_requires_csrf_token(client, storage):
    register(client)
    assert upload(client, {}).status_code == 403
    assert upload(client, {"X-CSRF-Token": "wrong"}).status_code == 403
    assert stored_files(storage) == []


# ---- ownership ----

def test_user_cannot_see_or_download_another_users_document(client, make_client):
    doc = upload(client, register(client, "a@x.io")).json()

    other = make_client()
    register(other, "b@x.io")
    assert other.get("/api/documents").json() == []
    r = other.get(f"/api/documents/{doc['id']}/download")
    assert r.status_code == 404  # 404, not 403: we don't reveal that the id exists


# ---- upload validation ----

@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "notes.txt", "content": PDF},  # wrong extension
        {"ctype": "text/plain"},  # wrong declared type
        {"content": b"MZ this is an exe renamed to .pdf"},  # wrong magic bytes
        {"content": b""},  # empty
        {"name": ""},  # no filename
    ],
)
def test_non_pdf_uploads_are_rejected_and_nothing_is_stored(client, storage, db, kwargs):
    r = upload(client, register(client), **kwargs)
    assert r.status_code in (400, 422)
    assert stored_files(storage) == []
    assert db.scalar(select(func.count()).select_from(Document)) == 0


def test_too_large_upload_is_rejected_and_partial_file_removed(client, storage, db, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    big = PDF + b"0" * (1024 * 1024)  # just over 1 MB
    r = upload(client, register(client), content=big)
    assert r.status_code == 413
    assert stored_files(storage) == []
    assert db.scalar(select(func.count()).select_from(Document)) == 0


def test_upload_at_the_limit_is_accepted(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    exact = PDF + b"0" * (1024 * 1024 - len(PDF))
    assert upload(client, register(client), content=exact).status_code == 201


def test_invalid_category_is_rejected(client):
    assert upload(client, register(client), category="prescriptions").status_code == 422


# ---- filenames and paths ----

@pytest.mark.parametrize(
    "raw, cleaned",
    [
        ("../../etc/evil.pdf", "evil.pdf"),
        ("..\\..\\windows\\evil.pdf", "evil.pdf"),
        ("/abs/path/x.pdf", "x.pdf"),
        ("bad\x00name\n.pdf", "badname.pdf"),
        ("ok.pdf", "ok.pdf"),
    ],
)
def test_clean_filename(raw, cleaned):
    assert clean_filename(raw) == cleaned


def test_malicious_filename_never_reaches_the_filesystem(client, storage, db):
    r = upload(client, register(client), name="../../etc/evil.pdf")
    assert r.status_code == 201
    assert r.json()["original_filename"] == "evil.pdf"
    (path,) = stored_files(storage)
    assert path.parent == storage.root  # inside the storage directory
    assert path.name == db.scalar(select(Document.storage_key))  # random name, not the user's
    assert "evil" not in path.name


def test_unicode_filename_is_downloadable(client):
    h = register(client)
    doc = upload(client, h, name="analize ăîșț.pdf").json()
    d = client.get(f"/api/documents/{doc['id']}/download")
    assert d.status_code == 200
    assert "UTF-8''" in d.headers["content-disposition"]


# ---- storage ----

def test_storage_rejects_keys_that_escape_the_directory(tmp_path):
    storage = LocalFileStorage(str(tmp_path / "uploads"))
    for bad in ["../x.pdf", "/etc/passwd", "sub/x.pdf", ".."]:
        with pytest.raises(ValueError):
            storage.open(bad)


def test_storage_removes_partial_file_when_chunks_fail(tmp_path):
    storage = LocalFileStorage(str(tmp_path / "uploads"))

    def failing_chunks():
        yield b"partial"
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        storage.save("k.pdf", failing_chunks())
    assert list(storage.root.iterdir()) == []


# ---- edge cases found with a coverage report ----

def test_malformed_document_id_is_rejected(client):
    h = register(client)
    assert client.get("/api/documents/not-a-uuid/download").status_code == 422
    assert client.patch("/api/documents/not-a-uuid", json={"title": "x"}, headers=h).status_code == 422


def test_download_of_a_document_whose_file_is_missing_returns_404(client, storage):
    doc = upload(client, register(client)).json()
    for path in storage.root.iterdir():
        path.unlink()
    r = client.get(f"/api/documents/{doc['id']}/download")
    assert r.status_code == 404


def test_very_long_filename_is_shortened_and_keeps_the_pdf_extension():
    cleaned = clean_filename("a" * 400 + ".pdf")
    assert len(cleaned) == 255 and cleaned.endswith(".pdf")


def test_failed_database_commit_leaves_no_orphan_file(db, storage, monkeypatch):
    user = User(email="u@x.io")
    db.add(user)
    db.commit()

    def broken_commit():
        raise RuntimeError("database went away")

    monkeypatch.setattr(db, "commit", broken_commit)
    metadata = DocumentMetadata(title="t", document_date=date(2026, 1, 1))
    with pytest.raises(RuntimeError):
        upload_document(
            db, storage, user, DocumentCategory.LAB_TEST, metadata, "a.pdf", "application/pdf", io.BytesIO(PDF)
        )
    assert list(storage.root.iterdir()) == []  # the saved file was removed again
