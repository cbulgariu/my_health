from sqlalchemy import select

from app.models import User

PASSWORD = "Abcdef1!"


def test_register_stores_lowercase_email_and_login_is_case_insensitive(client, make_client, db):
    r = client.post("/api/auth/register", json={"email": "Mixed@Example.COM", "password": PASSWORD})
    assert r.status_code == 201
    assert db.scalar(select(User.email)) == "mixed@example.com"
    r = make_client().post("/api/auth/login", json={"email": "MIXED@example.com", "password": PASSWORD})
    assert r.status_code == 200


def test_duplicate_email_in_other_case_is_rejected(client, make_client):
    client.post("/api/auth/register", json={"email": "a@x.io", "password": PASSWORD})
    r = make_client().post("/api/auth/register", json={"email": "A@X.IO", "password": PASSWORD})
    assert r.status_code == 409


def test_logout_needs_csrf_token(client):
    auth = client.post("/api/auth/register", json={"email": "a@x.io", "password": PASSWORD}).json()
    assert client.post("/api/auth/logout").status_code == 403
    r = client.post("/api/auth/logout", headers={"X-CSRF-Token": auth["csrf_token"]})
    assert r.status_code == 204
    assert client.get("/api/auth/me").status_code == 401
