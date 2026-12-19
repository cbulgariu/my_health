"""Database objects the text search needs: the `unaccent` extension and a text search config.

`ro_unaccent` = PostgreSQL's built-in Romanian config (stemming + stop words) with accents
removed first, so "consultație", "consultatie" and "consultaţie" all match each other.

Used by the Alembic migration and by the test setup (tests build their tables from the models,
not from migrations), so the two cannot drift apart.
"""

from sqlalchemy import text
from sqlalchemy.engine import Connection

SEARCH_CONFIG = "ro_unaccent"


def create_search_config(conn: Connection) -> None:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
    exists = conn.scalar(text("SELECT 1 FROM pg_ts_config WHERE cfgname = :n"), {"n": SEARCH_CONFIG})
    if not exists:
        conn.execute(text(f"CREATE TEXT SEARCH CONFIGURATION {SEARCH_CONFIG} (COPY = romanian)"))
        conn.execute(
            text(
                f"ALTER TEXT SEARCH CONFIGURATION {SEARCH_CONFIG} "
                "ALTER MAPPING FOR hword, hword_part, word WITH unaccent, romanian_stem"
            )
        )
