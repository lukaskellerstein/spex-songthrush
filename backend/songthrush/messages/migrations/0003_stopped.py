"""Families that nothing is sent to any more."""

import sqlalchemy as sa
from alembic import op

revision = "messages_0003"
down_revision = "messages_0002"


def upgrade() -> None:
    op.create_table("stopped", sa.Column("account_id", sa.String(36), primary_key=True))
