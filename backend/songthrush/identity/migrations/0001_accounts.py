"""Accounts and one-time sign-in links."""

import sqlalchemy as sa
from alembic import op

from songthrush.common.schema import create_common_tables

revision = "identity_0001"
down_revision = None


def upgrade() -> None:
    create_common_tables()
    op.create_table(
        "accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("password_hash", sa.String(200)),
        sa.Column("active", sa.Boolean, nullable=False),
    )
    # At most one director.
    op.create_index(
        "one_director",
        "accounts",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'director'"),
        sqlite_where=sa.text("role = 'director'"),
    )
    op.create_table(
        "login_links",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("expires_at", sa.Float(precision=53), nullable=False),
        sa.Column("used_at", sa.Float(precision=53)),
    )
