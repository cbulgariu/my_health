from tests.test_documents import PDF, register, upload


def test_view_shows_the_pdf_inline_and_download_still_attaches(client, storage):
    h = register(client)
    doc = upload(client, h, name="analize ț.pdf").json()

    view = client.get(f"/api/documents/{doc['id']}/view")
    assert view.status_code == 200 and view.content == PDF
    assert view.headers["content-type"] == "application/pdf"
    assert view.headers["content-disposition"].startswith("inline;")
    assert "filename*=UTF-8''" in view.headers["content-disposition"]
    assert view.headers["x-content-type-options"] == "nosniff"

    download = client.get(f"/api/documents/{doc['id']}/download")
    assert download.headers["content-disposition"].startswith("attachment;")


def test_view_is_private_like_download(client, make_client, storage):
    doc = upload(client, register(client, "a@x.io")).json()
    assert make_client().get(f"/api/documents/{doc['id']}/view").status_code == 401
    other = make_client()
    register(other, "b@x.io")
    assert other.get(f"/api/documents/{doc['id']}/view").status_code == 404
    assert other.get("/api/documents/not-a-uuid/view").status_code == 422
    assert client.get("/api/documents/00000000-0000-0000-0000-000000000000/view").status_code == 404


def test_view_of_a_missing_file_is_404(client, storage):
    doc = upload(client, register(client)).json()
    for f in storage.root.iterdir():
        f.unlink()
    assert client.get(f"/api/documents/{doc['id']}/view").status_code == 404


def test_prescription_view(client, make_client, storage):
    h = register(client)
    t = client.post("/api/treatments", json={"name": "X", "start_date": "2026-03-01"}, headers=h).json()
    f = client.post(
        f"/api/treatments/{t['id']}/files", files={"file": ("rx.pdf", PDF, "application/pdf")}, headers=h
    ).json()["files"][0]
    url = f"/api/treatments/{t['id']}/files/{f['id']}"

    view = client.get(f"{url}/view")
    assert view.status_code == 200 and view.content == PDF
    assert view.headers["content-disposition"].startswith("inline;")
    assert client.get(f"{url}/download").headers["content-disposition"].startswith("attachment;")

    other = make_client()
    register(other, "b@x.io")
    assert other.get(f"{url}/view").status_code == 404
    assert make_client().get(f"{url}/view").status_code == 401
