"""document metadata: title, document date, facility, doctor, notes

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-19
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Adding a NOT NULL column to a table that already has rows needs three steps:
    # 1) add it as nullable, 2) fill it for the existing rows, 3) make it NOT NULL.
    op.add_column("documents", sa.Column("title", sa.String(200), nullable=True))
    op.add_column("documents", sa.Column("document_date", sa.Date(), nullable=True))
    op.add_column("documents", sa.Column("facility", sa.String(200), nullable=True))
    op.add_column("documents", sa.Column("doctor", sa.String(200), nullable=True))
    op.add_column("documents", sa.Column("notes", sa.Text(), nullable=True))

    # Existing documents: title = filename without ".pdf", date = the upload date.
    op.execute(
        "UPDATE documents SET "
        "title = left(regexp_replace(original_filename, '\\.pdf$', '', 'i'), 200), "
        "document_date = created_at::date"
    )
    op.alter_column("documents", "title", nullable=False)
    op.alter_column("documents", "document_date", nullable=False)


def downgrade() -> None:
    for column in ("notes", "doctor", "facility", "document_date", "title"):
        op.drop_column("documents", column)
