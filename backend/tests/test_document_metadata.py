from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import Document
from tests.test_documents import PASSWORD, register, upload


def patch(client, headers, doc_id, body):
    return client.patch(f"/api/documents/{doc_id}", json=body, headers=headers)


# ---- metadata on upload ----

def test_metadata_is_saved_and_returned(client):
    h = register(client)
    r = upload(
        client,
        h,
        title="  Brain MRI  ",
        document_date="2025-11-20",
        facility="Regina Maria",
        doctor="Dr. Popescu",
        notes="Follow up in 6 months",
        category="imaging",
    )
    assert r.status_code == 201
    doc = r.json()
    assert doc["title"] == "Brain MRI"  # trimmed
    assert doc["document_date"] == "2025-11-20"
    assert (doc["facility"], doc["doctor"]) == ("Regina Maria", "Dr. Popescu")
    assert doc["notes"] == "Follow up in 6 months"
    assert doc["original_filename"] == "report.pdf"  # the real filename is kept separately


def test_optional_fields_can_be_omitted_or_blank(client):
    h = register(client)
    doc = upload(client, h, facility="   ", doctor="").json()  # blank -> nothing entered
    assert doc["facility"] is None and doc["doctor"] is None and doc["notes"] is None


@pytest.mark.parametrize("missing", ["title", "document_date"])
def test_title_and_date_are_required(client, storage, missing):
    r = upload(client, register(client), **{missing: None})
    assert r.status_code == 422
    assert list(storage.root.iterdir()) == []  # nothing saved


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "   "},
        {"title": "x" * 201},
        {"facility": "x" * 201},
        {"notes": "x" * 2001},
        {"document_date": "not-a-date"},
        {"document_date": (date.today() + timedelta(days=30)).isoformat()},
    ],
)
def test_invalid_metadata_is_rejected_and_nothing_is_stored(client, storage, fields):
    assert upload(client, register(client), **fields).status_code == 422
    assert list(storage.root.iterdir()) == []


def test_today_is_accepted_as_document_date(client):
    assert upload(client, register(client), document_date=date.today().isoformat()).status_code == 201


# ---- editing ----

def test_patch_changes_only_the_fields_sent(client):
    h = register(client)
    doc = upload(client, h, facility="Clinic A", doctor="Dr. X", notes="old").json()
    r = patch(client, h, doc["id"], {"title": "New title", "notes": "new note"})
    assert r.status_code == 200
    body = r.json()
    assert (body["title"], body["notes"]) == ("New title", "new note")
    assert (body["facility"], body["doctor"]) == ("Clinic A", "Dr. X")  # untouched
    assert body["document_date"] == doc["document_date"]


def test_patch_null_clears_optional_fields_but_not_required_ones(client):
    h = register(client)
    doc = upload(client, h, facility="Clinic A", notes="n").json()
    r = patch(client, h, doc["id"], {"facility": None, "notes": ""})
    assert r.json()["facility"] is None and r.json()["notes"] is None
    assert patch(client, h, doc["id"], {"title": None}).status_code == 422
    assert patch(client, h, doc["id"], {"document_date": None}).status_code == 422


def test_patch_validates_like_upload(client):
    h = register(client)
    doc = upload(client, h).json()
    future = (date.today() + timedelta(days=30)).isoformat()
    assert patch(client, h, doc["id"], {"document_date": future}).status_code == 422
    assert patch(client, h, doc["id"], {"title": ""}).status_code == 422


def test_patch_cannot_touch_file_or_ownership_fields(client, db):
    h = register(client)
    doc = upload(client, h).json()
    before = db.scalar(select(Document))
    db.refresh(before)
    key, sha, owner = before.storage_key, before.content_sha256, before.user_id
    for forbidden in ("storage_key", "user_id", "content_sha256", "original_filename", "size_bytes"):
        assert patch(client, h, doc["id"], {forbidden: "hacked"}).status_code == 422
    patch(client, h, doc["id"], {"title": "ok"})
    db.refresh(before)
    assert (before.storage_key, before.content_sha256, before.user_id) == (key, sha, owner)


def test_patch_requires_login_and_csrf(client):
    h = register(client)
    doc = upload(client, h).json()
    assert patch(client, {}, doc["id"], {"title": "x"}).status_code == 403  # no CSRF token
    client.cookies.clear()
    assert patch(client, h, doc["id"], {"title": "x"}).status_code == 401  # not logged in


def test_user_cannot_edit_another_users_document(client, make_client, db):
    doc = upload(client, register(client, "a@x.io"), title="Mine").json()
    other = make_client()
    other_headers = register(other, "b@x.io")
    assert patch(other, other_headers, doc["id"], {"title": "Hijacked"}).status_code == 404
    assert db.scalar(select(Document.title)) == "Mine"


# ---- search and ordering ----

def titles(client, **params):
    return [d["title"] for d in client.get("/api/documents", params=params).json()]


def test_list_is_ordered_by_document_date_not_upload_order(client):
    h = register(client)
    upload(client, h, title="middle", document_date="2025-06-01")
    upload(client, h, title="oldest", document_date="2024-01-01")
    upload(client, h, title="newest", document_date="2026-02-01")
    assert titles(client) == ["newest", "middle", "oldest"]


def test_search_matches_every_text_field_case_insensitively(client):
    h = register(client)
    upload(client, h, title="Hemoleucograma", facility="Synevo", doctor="Dr. Ionescu", notes="fasting")
    upload(client, h, title="Other", name="unrelated.pdf")
    assert titles(client, q="hemoleu") == ["Hemoleucograma"]  # title
    assert titles(client, q="SYNEVO") == ["Hemoleucograma"]  # facility
    assert titles(client, q="ionescu") == ["Hemoleucograma"]  # doctor
    assert titles(client, q="fast") == ["Hemoleucograma"]  # notes
    assert titles(client, q="unrelated") == ["Other"]  # original filename
    assert titles(client, q="nothing-like-this") == []


def test_search_treats_wildcards_as_plain_characters(client):
    h = register(client)
    upload(client, h, title="Plain title")
    upload(client, h, title="100% sure")
    upload(client, h, title="a_b")
    assert titles(client, q="%") == ["100% sure"]  # not "match everything"
    assert titles(client, q="_") == ["a_b"]


def test_search_combines_with_category_and_stays_private(client, make_client):
    h = register(client, "a@x.io")
    upload(client, h, title="MRI knee", category="imaging")
    upload(client, h, title="MRI report", category="consultation")
    assert titles(client, q="mri", category="imaging") == ["MRI knee"]

    other = make_client()
    register(other, "b@x.io")
    assert other.get("/api/documents", params={"q": "mri"}).json() == []  # never sees A's documents


def test_search_text_length_is_limited(client):
    register(client)
    assert client.get("/api/documents", params={"q": "x" * 101}).status_code == 422
