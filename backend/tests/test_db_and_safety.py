import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import AuthIdentity, User
from tests.safety import UnsafeTestDatabase, assert_safe_test_database

DEV = "postgresql+psycopg://u:p@db:5432/myhealth"


# ---- database constraints ----

def test_database_rejects_mixed_case_email(db):
    db.add(User(email="Mixed@X.io"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_database_rejects_duplicate_provider_subject(db):
    a, b = User(email="a@x.io"), User(email="b@x.io")
    db.add_all([a, b])
    db.flush()
    db.add_all(
        [
            AuthIdentity(user_id=a.id, provider="google", provider_subject="s"),
            AuthIdentity(user_id=b.id, provider="google", provider_subject="s"),
        ]
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_database_rejects_second_identity_of_same_provider_for_a_user(db):
    a = User(email="a@x.io")
    db.add(a)
    db.flush()
    db.add_all(
        [
            AuthIdentity(user_id=a.id, provider="google", provider_subject="s1"),
            AuthIdentity(user_id=a.id, provider="google", provider_subject="s2"),
        ]
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_tests_run_against_the_test_database(db):
    assert db.scalar(text("select current_database()")) == "myhealth_test"


# ---- the safety guard itself ----

def test_guard_accepts_the_test_database():
    url = "postgresql+psycopg://u:p@db:5432/myhealth_test"
    assert assert_safe_test_database(url, DEV) == "myhealth_test"


@pytest.mark.parametrize(
    "test_url",
    [None, "", DEV, "postgresql+psycopg://u:p@db:5432/other", "postgresql+psycopg://u:p@db:5432/postgres"],
)
def test_guard_rejects_anything_else(test_url):
    with pytest.raises(UnsafeTestDatabase):
        assert_safe_test_database(test_url, DEV)


def test_guard_rejects_when_dev_database_is_also_named_test():
    url = "postgresql+psycopg://u:p@db:5432/myhealth_test"
    with pytest.raises(UnsafeTestDatabase):
        assert_safe_test_database(url, url)
