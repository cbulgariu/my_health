import os

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker

from tests.safety import UnsafeTestDatabase, assert_safe_test_database

# Runs at import time, before any fixture or test: abort the whole run if unsafe.
try:
    TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
    TEST_DB_NAME = assert_safe_test_database(TEST_DATABASE_URL, os.environ.get("DATABASE_URL"))
except UnsafeTestDatabase as exc:
    pytest.exit(f"Refusing to run tests: {exc}", returncode=2)

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.routers.auth import get_google_verifier  # noqa: E402
from app.search_setup import create_search_config  # noqa: E402
from app.services.google import GoogleIdentity, InvalidGoogleToken  # noqa: E402
from app.services.storage import LocalFileStorage, get_storage  # noqa: E402


def _ensure_test_database() -> None:
    """Create myhealth_test if missing. Never drops or touches any other database."""
    admin = create_engine(
        make_url(TEST_DATABASE_URL).set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB_NAME})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine():
    _ensure_test_database()
    eng = create_engine(TEST_DATABASE_URL)
    # Rebuild the tables from the models at the start of every test run, so the test database
    # can never be out of date after a model change. Only ever the test database (guarded above).
    assert eng.url.database == TEST_DB_NAME
    Base.metadata.drop_all(eng)
    with eng.begin() as conn:
        create_search_config(conn)  # the text index in the models needs it (migration 0006 does the same)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_tables(engine):
    # Defense in depth: only ever truncate the test database.
    assert engine.url.database == TEST_DB_NAME
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, auth_identities, sessions, documents CASCADE"))


@pytest.fixture
def db(engine):
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


class FakeGoogle:
    """Stands in for services.google.verify_google_id_token (no network, no real Google)."""

    def __init__(self) -> None:
        self.identities: dict[str, GoogleIdentity] = {}

    def add(self, token: str, sub: str, email: str, verified: bool = True) -> str:
        self.identities[token] = GoogleIdentity(sub=sub, email=email, email_verified=verified)
        return token

    def __call__(self, token: str, expected_nonce: str | None) -> GoogleIdentity:
        if not expected_nonce:  # same rule as the real verifier
            raise InvalidGoogleToken("Missing nonce")
        if token not in self.identities:
            raise InvalidGoogleToken("bad token")
        return self.identities[token]


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def storage(tmp_path) -> LocalFileStorage:
    """Uploaded files go to a throwaway directory, never to the real uploads volume."""
    return LocalFileStorage(str(tmp_path / "uploads"))


@pytest.fixture
def make_client(engine, google, storage, monkeypatch):
    """Factory: each call is a separate browser with its own cookie jar."""
    monkeypatch.setattr(settings, "cookie_secure", False)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_google_verifier] = lambda: google
    app.dependency_overrides[get_storage] = lambda: storage
    clients: list[TestClient] = []

    def make() -> TestClient:
        c = TestClient(app)
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.close()
    app.dependency_overrides.clear()


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()
