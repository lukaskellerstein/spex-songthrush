"""The first migration of every service creates the common tables."""

import sqlalchemy as sa
from alembic import op


def create_common_tables() -> None:
    op.create_table(
        "event_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("created_at", sa.Float(precision=53), nullable=False),
    )
    op.create_table(
        "event_inbox",
        sa.Column("consumer", sa.String(200), primary_key=True),
        sa.Column("event_id", sa.String(36), primary_key=True),
    )
    op.create_table(
        "revoked_sessions",
        sa.Column("account_id", sa.String(36), primary_key=True),
        sa.Column("revoked_before", sa.Float(precision=53), nullable=False),
    )
