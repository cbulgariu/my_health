"""Guard that makes it impossible for tests to touch the development database."""

from sqlalchemy.engine import make_url

TEST_DB_NAME = "myhealth_test"


class UnsafeTestDatabase(Exception):
    pass


def assert_safe_test_database(test_url: str | None, dev_url: str | None) -> str:
    """Return the test database name, or raise if it could be the development database."""
    if not test_url:
        raise UnsafeTestDatabase("TEST_DATABASE_URL is not set")
    test_db = make_url(test_url).database
    dev_db = make_url(dev_url).database if dev_url else None
    if test_db != TEST_DB_NAME:
        raise UnsafeTestDatabase(f"Test database must be named {TEST_DB_NAME!r}, got {test_db!r}")
    if test_db == dev_db:
        raise UnsafeTestDatabase("TEST_DATABASE_URL points at the development database")
    return test_db
