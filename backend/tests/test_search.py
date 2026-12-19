from app.services.search import build_query
from tests.test_documents import register, upload
from tests.test_text_extraction import text_pdf

LAB = text_pdf("TGO 25 U/L (10-40)", "TGP 31 U/L (10-45)")
LAB_OLD = text_pdf("TGO 48 U/L (10-40)")
ORL = text_pdf("Consultatie ORL: sinuzita cronica, se recomanda tratament")


def search(client, q, **params):
    return client.get("/api/search", params={"q": q, **params})


def test_finds_a_value_by_its_name(client, storage):
    h = register(client)
    upload(client, h, content=LAB, title="Blood test")
    hits = search(client, "TGO").json()
    assert len(hits) == 1
    assert "TGO 25 U/L" in hits[0]["content"]
    assert hits[0]["title"] == "Blood test" and hits[0]["source_type"] == "document"
    assert hits[0]["category"] == "lab_test" and hits[0]["source_date"] == "2026-03-05"


def test_question_words_are_or_not_and(client, storage):
    h = register(client)
    upload(client, h, content=LAB)
    # "care", "este", "valoarea"... do not occur in the PDF; TGO does, so it still matches
    assert len(search(client, "Care este ultima valoare pentru TGO din analizele mele?").json()) == 1
    assert search(client, "colesterol").json() == []


def test_accents_and_case_are_ignored(client, storage):
    h = register(client)
    upload(client, h, content=ORL, category="consultation", title="ORL")
    for q in ["consultație", "CONSULTATIE", "sinuzită", "consultaţie"]:  # ț, T, ă, cedilla variant
        assert len(search(client, q).json()) == 1, q


def test_sort_by_date_puts_the_latest_first(client, storage):
    h = register(client)
    upload(client, h, content=LAB_OLD, title="Old", document_date="2025-01-10")
    upload(client, h, content=LAB, title="New", document_date="2026-03-05")
    assert [x["title"] for x in search(client, "TGO", sort="date").json()] == ["New", "Old"]
    assert search(client, "TGO", sort="date", limit=1).json()[0]["title"] == "New"


def test_other_users_text_is_never_returned(client, storage):
    h = register(client, "a@x.io")
    upload(client, h, content=LAB, title="Mine")
    client.post("/api/auth/logout", headers=h)
    register(client, "b@x.io")
    assert search(client, "TGO").json() == []


def test_prescription_text_is_found_with_the_treatment_name(client, storage):
    h = register(client)
    t = client.post("/api/treatments", json={"name": "Antibiotic", "start_date": "2026-02-01"}, headers=h).json()
    client.post(
        f"/api/treatments/{t['id']}/files",
        files={"file": ("rx.pdf", text_pdf("Amoxicillin 500 mg de 3 ori pe zi"), "application/pdf")},
        headers=h,
    )
    hit = search(client, "amoxicillin").json()[0]
    assert hit["source_type"] == "prescription" and hit["title"] == "Antibiotic"
    assert hit["source_id"] == t["id"] and hit["category"] is None and hit["source_date"] == "2026-02-01"


def test_search_needs_login_and_valid_input(client):
    assert search(client, "TGO").status_code == 401
    register(client)
    assert search(client, "").status_code == 422
    assert search(client, "x" * 201).status_code == 422
    assert search(client, "TGO", limit=21).status_code == 422
    assert search(client, "TGO", sort="random").status_code == 422
    assert search(client, "a ! b & :* ' ; --").status_code == 200  # operators are harmless
    assert search(client, "și și").json() == []  # only stop words: no error, no hits


def test_build_query_keeps_only_words():
    assert build_query("TGO & (valoare) | !x :* '; DROP") == "tgo | valoare | drop"
    assert build_query("a b") == ""
    assert build_query("Tgo tgo TGO") == "tgo"
    assert build_query("w1 w2 w3 w4 w5 w6 w7 w8 w9 w10 w11 w12 w13 w14").count("|") == 11


def test_names_joined_by_slashes_are_searchable_one_by_one(client, storage):
    """Regression: PostgreSQL read "GOT/AST/TGO" as one file-path word, so "TGO" found nothing."""
    h = register(client)
    upload(client, h, content=text_pdf("ASPARTATAMINOTRANSFERAZA GOT/AST/TGO 25.4 U/L [10 - 50]"), title="Buletin")
    for q in ["TGO", "tgo", "AST", "GOT", "Care e valoarea TGO?"]:
        hits = search(client, q).json()
        assert len(hits) == 1 and "25.4 U/L" in hits[0]["content"], q
    assert len(search(client, "U").json()) == 0  # one-letter words are dropped, as before
    assert len(search(client, "aspartataminotransferaza").json()) == 1


def test_hits_carry_the_clinic_or_laboratory(client, storage):
    h = register(client)
    upload(client, h, content=LAB, title="Blood test", facility="Synevo")
    assert search(client, "TGO").json()[0]["facility"] == "Synevo"
    upload(client, h, content=LAB_OLD, title="No clinic", document_date="2025-01-10")
    facilities = {x["title"]: x["facility"] for x in search(client, "TGO").json()}
    assert facilities == {"Blood test": "Synevo", "No clinic": None}
