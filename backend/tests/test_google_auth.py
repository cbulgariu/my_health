from sqlalchemy import func, select

from app.models import AuthIdentity, User

PASSWORD = "Abcdef1!"


def google_login(client, token):
    """Mimics the browser: get a nonce (sets the cookie), then post the Google credential."""
    assert client.post("/api/auth/google/nonce").status_code == 200
    return client.post("/api/auth/google", json={"id_token": token})


def google_link(client, token, csrf):
    assert client.post("/api/auth/google/nonce").status_code == 200
    return client.post("/api/auth/google/link", json={"id_token": token}, headers={"X-CSRF-Token": csrf})


def register(client, email="a@x.io"):
    r = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201
    return r.json()


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_new_google_user_is_created_and_logged_in(client, google, db):
    google.add("t1", sub="g-1", email="New@Gmail.com")
    r = google_login(client, "t1")
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "new@gmail.com"
    assert r.json()["csrf_token"]
    assert client.get("/api/auth/me").status_code == 200  # session cookie works
    user = db.scalar(select(User))
    assert user.password_hash is None
    assert count(db, AuthIdentity) == 1


def test_unverified_email_cannot_create_account(client, google, db):
    google.add("t1", sub="g-1", email="new@gmail.com", verified=False)
    assert google_login(client, "t1").status_code == 403
    assert count(db, User) == 0


def test_known_sub_logs_in_without_creating_another_user(client, make_client, google, db):
    google.add("t1", sub="g-1", email="new@gmail.com")
    first = google_login(client, "t1").json()["user"]["id"]
    second = google_login(make_client(), "t1").json()["user"]["id"]
    assert first == second
    assert count(db, User) == 1


def test_email_of_existing_account_is_not_auto_linked(client, make_client, google, db):
    register(client, "a@x.io")
    google.add("t1", sub="g-evil", email="A@X.io", verified=True)
    attacker = make_client()
    r = google_login(attacker, "t1")
    assert r.status_code == 409
    assert "session" not in attacker.cookies
    assert count(db, AuthIdentity) == 0


def test_link_requires_session(client, google):
    google.add("t1", sub="g-1", email="a@x.io")
    client.post("/api/auth/google/nonce")
    r = client.post("/api/auth/google/link", json={"id_token": "t1"}, headers={"X-CSRF-Token": "x"})
    assert r.status_code == 401


def test_link_requires_csrf_token(client, google, db):
    register(client)
    google.add("t1", sub="g-1", email="a@x.io")
    client.post("/api/auth/google/nonce")
    r = client.post("/api/auth/google/link", json={"id_token": "t1"})
    assert r.status_code == 403
    assert count(db, AuthIdentity) == 0


def test_link_then_google_login_reaches_same_account_and_email_is_unchanged(
    client, make_client, google, db
):
    auth = register(client, "a@x.io")
    google.add("t1", sub="g-1", email="different@gmail.com")  # Google email differs
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 204
    assert db.scalar(select(User.email)) == "a@x.io"  # never changed by linking

    r = google_login(make_client(), "t1")
    assert r.status_code == 200
    assert r.json()["user"]["id"] == auth["user"]["id"]
    assert count(db, User) == 1


def test_link_is_idempotent(client, google, db):
    auth = register(client)
    google.add("t1", sub="g-1", email="a@x.io")
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 204
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 204
    assert count(db, AuthIdentity) == 1


def test_link_requires_verified_email(client, google, db):
    auth = register(client)
    google.add("t1", sub="g-1", email="a@x.io", verified=False)
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 403
    assert count(db, AuthIdentity) == 0


def test_cannot_link_google_account_owned_by_another_user(client, make_client, google, db):
    google.add("t1", sub="g-1", email="owner@gmail.com")
    assert google_login(make_client(), "t1").status_code == 200
    auth = register(client, "other@x.io")
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 409
    assert count(db, AuthIdentity) == 1


def test_user_cannot_link_a_second_google_account(client, google, db):
    auth = register(client)
    google.add("t1", sub="g-1", email="a@gmail.com")
    google.add("t2", sub="g-2", email="b@gmail.com")
    assert google_link(client, "t1", auth["csrf_token"]).status_code == 204
    assert google_link(client, "t2", auth["csrf_token"]).status_code == 409
    assert count(db, AuthIdentity) == 1


def test_invalid_token_is_rejected(client):
    assert google_login(client, "garbage").status_code == 401


def test_missing_nonce_cookie_is_rejected(client, google, db):
    google.add("t1", sub="g-1", email="new@gmail.com")
    r = client.post("/api/auth/google", json={"id_token": "t1"})  # no /nonce call first
    assert r.status_code == 401
    assert count(db, User) == 0


def test_nonce_cookie_is_cleared_after_success_and_after_failure(client, google):
    google.add("t1", sub="g-1", email="new@gmail.com")
    google_login(client, "t1")
    assert "g_nonce" not in client.cookies

    client.post("/api/auth/google/nonce")
    assert "g_nonce" in client.cookies
    r = client.post("/api/auth/google", json={"id_token": "garbage"})
    assert r.status_code == 401
    assert "g_nonce" not in client.cookies


def test_google_only_user_cannot_log_in_with_a_password(client, make_client, google):
    google.add("t1", sub="g-1", email="new@gmail.com")
    google_login(client, "t1")
    r = make_client().post("/api/auth/login", json={"email": "new@gmail.com", "password": PASSWORD})
    assert r.status_code == 401


def test_password_registration_cannot_take_over_a_google_only_email(client, make_client, google):
    google.add("t1", sub="g-1", email="new@gmail.com")
    google_login(client, "t1")
    r = make_client().post("/api/auth/register", json={"email": "new@gmail.com", "password": PASSWORD})
    assert r.status_code == 409
