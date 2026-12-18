"""email lowercase check and one identity per provider per user

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint("ck_users_email_lowercase", "users", "email = lower(email)")
    op.create_unique_constraint(
        "uq_auth_identities_user_provider", "auth_identities", ["user_id", "provider"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_auth_identities_user_provider", "auth_identities", type_="unique")
    op.drop_constraint("ck_users_email_lowercase", "users", type_="check")
