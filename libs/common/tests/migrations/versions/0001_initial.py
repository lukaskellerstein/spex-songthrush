from alembic import op

from songthrush_common.migrations import create_outbox_inbox

revision = "0001"
down_revision = None


def upgrade() -> None:
    create_outbox_inbox(op)
    op.execute("CREATE TABLE effects (id serial PRIMARY KEY, note text NOT NULL)")
