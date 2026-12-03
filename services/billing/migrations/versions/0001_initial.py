"""Outbox and inbox."""

from alembic import op

from songthrush_common.migrations import create_outbox_inbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    create_outbox_inbox(op)
