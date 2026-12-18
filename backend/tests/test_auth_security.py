"""Password rules, sessions, Origin and CSRF checks for the email/password flow."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.models import Session as LoginSession
from app.models import User
from tests.test_documents import PASSWORD, PDF, register, upload

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"


def post_register(client, email="a@x.io", password=PASSWORD, **kwargs):
    return client.post(REGISTER, json={"email": email, "password": password}, **kwargs)


def test_health_endpoint(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# ---- password rules and email ----

@pytest.mark.parametrize(
    "password, reason",
    [
        ("Ab1!", "at least 6"),
        ("A1!" + "a" * 130, "at most 128"),
        ("abcdef1!", "uppercase"),
        ("ABCDEF1!", "lowercase"),
        ("Abcdefg!", "digit"),
        ("Abcdefg1", "punctuation"),
    ],
)
def test_each_password_rule_is_enforced(client, db, password, reason):
    r = post_register(client, password=password)
    assert r.status_code == 422
    assert reason in str(r.json())
    assert db.scalar(select(User)) is None


def test_a_password_meeting_every_rule_is_accepted(client):
    assert post_register(client, password="Abc12!").status_code == 201  # exactly 6 characters


@pytest.mark.parametrize("email", ["nope", "a@", "@x.io", "a b@x.io", ""])
def test_invalid_email_is_rejected(client, email):
    assert post_register(client, email=email).status_code == 422


# ---- login ----

def test_wrong_password_and_unknown_user_get_the_same_answer(client, make_client):
    register(client)
    wrong = make_client().post(LOGIN, json={"email": "a@x.io", "password": "Wrong1!x"})
    unknown = make_client().post(LOGIN, json={"email": "nobody@x.io", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_the_internal_dummy_password_does_not_log_anyone_in(client):
    # An unknown email is checked against a dummy hash (to hide timing). Knowing that
    # dummy password must not turn "unknown user" into a successful login.
    r = client.post(LOGIN, json={"email": "nobody@x.io", "password": "dummy-password-for-timing"})
    assert r.status_code == 401


# ---- sessions ----

def test_session_cookie_flags(client):
    r = post_register(client)
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert f"max-age={7 * 24 * 3600}" in cookie


def test_every_login_creates_a_new_session_token(client):
    register(client)
    first = client.cookies.get("session")
    client.post(LOGIN, json={"email": "a@x.io", "password": PASSWORD})
    assert client.cookies.get("session") != first


def test_database_never_stores_the_raw_token_or_password(client, db):
    register(client)
    token = client.cookies.get("session")
    row = db.scalar(select(LoginSession))
    assert row.token_hash != token and len(row.token_hash) == 64  # SHA-256 hex digest
    assert db.scalar(select(User.password_hash)).startswith("$argon2id$")


def test_expired_session_is_rejected_and_removed(client, db):
    register(client)
    db.execute(update(LoginSession).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401
    assert db.scalar(select(LoginSession)) is None


def test_logout_invalidates_the_session_everywhere(client, make_client):
    auth = register(client)
    stolen_cookie = client.cookies.get("session")
    assert client.post("/api/auth/logout", headers=auth).status_code == 204
    thief = make_client()
    thief.cookies.set("session", stolen_cookie)
    assert thief.get("/api/auth/me").status_code == 401


# ---- Origin check ----

def test_write_from_a_foreign_origin_is_refused(client, db):
    r = post_register(client, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert db.scalar(select(User)) is None


def test_write_from_an_allowed_origin_or_without_origin_passes(client, make_client):
    assert post_register(client, email="a@x.io", headers={"Origin": "http://localhost:5173"}).status_code == 201
    assert post_register(make_client(), email="b@x.io").status_code == 201  # curl-like: no Origin


def test_reads_are_not_subject_to_the_origin_check(client):
    assert client.get("/api/health", headers={"Origin": "http://evil.example"}).status_code == 200


# ---- CSRF: every state-changing endpoint of a logged-in user ----

def test_every_state_changing_endpoint_requires_the_csrf_token(client):
    headers = register(client)
    doc_id = upload(client, headers).json()["id"]
    google_body = {"id_token": "x"}
    requests = [
        ("post", "/api/auth/logout", {}),
        ("post", "/api/auth/google/link", {"json": google_body}),
        ("post", "/api/documents", {"data": {"category": "lab_test", "title": "t", "document_date": "2026-01-01"},
                                    "files": {"file": ("a.pdf", PDF, "application/pdf")}}),
        ("patch", f"/api/documents/{doc_id}", {"json": {"title": "x"}}),
    ]
    for method, url, kwargs in requests:
        missing = getattr(client, method)(url, **kwargs)
        wrong = getattr(client, method)(url, headers={"X-CSRF-Token": "wrong"}, **kwargs)
        assert missing.status_code == 403, (method, url, "no token")
        assert wrong.status_code == 403, (method, url, "wrong token")
    assert client.get("/api/auth/me").status_code == 200  # still logged in: nothing went through
