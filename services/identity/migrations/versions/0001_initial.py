"""Accounts, sessions, sign-in links, rate limits, outbox and inbox."""

import sqlalchemy as sa
from alembic import op

from songthrush_common.migrations import create_outbox_inbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _timestamp(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    create_outbox_inbox(op)
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=True),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("family_version", sa.Integer(), nullable=True),
        _timestamp("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_accounts"),
        sa.CheckConstraint(
            "role in ('parent', 'office', 'director', 'teacher')", name="ck_accounts_role"
        ),
        sa.CheckConstraint(
            "(role = 'parent') = (family_id is not null)", name="ck_accounts_family"
        ),
    )
    op.create_index(
        "uq_accounts_staff_email",
        "accounts",
        ["email"],
        unique=True,
        postgresql_where=sa.text("role <> 'parent'"),
    )
    op.create_index(
        "uq_accounts_parent_family",
        "accounts",
        ["family_id"],
        unique=True,
        postgresql_where=sa.text("role = 'parent'"),
    )
    op.create_index("ix_accounts_email", "accounts", ["email"])
    for table in ("sessions", "signin_links"):
        columns = [
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("token_hash", sa.String(), nullable=False),
            sa.Column("account_id", sa.Uuid(), nullable=False),
            _timestamp("created_at"),
            _timestamp("expires_at"),
        ]
        if table == "signin_links":
            columns.append(_timestamp("used_at", nullable=True))
        op.create_table(
            table,
            *columns,
            sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
            sa.UniqueConstraint("token_hash", name=f"uq_{table}_token_hash"),
            sa.ForeignKeyConstraint(
                ["account_id"],
                ["accounts.id"],
                ondelete="CASCADE",
                name=f"fk_{table}_account_id_accounts",
            ),
        )
        op.create_index(f"ix_{table}_account_id", table, ["account_id"])
    op.create_table(
        "rate_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        _timestamp("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_rate_events"),
    )
    op.create_index("ix_rate_events_key", "rate_events", ["key", "created_at"])
