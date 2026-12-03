"""Tell messages about the families that were saved before it listened."""

import uuid

import sqlalchemy as sa
from alembic import op

from songthrush.common import clock
from songthrush.common.fields import FAMILY_SAVED

revision = "school_0005"
down_revision = "school_0004"


def upgrade() -> None:
    families = sa.table(
        "families",
        *[sa.column(name) for name in ("account_id", "email", "name", "phone", "language")],
    )
    outbox = sa.table(
        "event_outbox",
        sa.column("id"),
        sa.column("subject"),
        sa.column("payload", sa.JSON),
        sa.column("created_at"),
    )
    for row in op.get_bind().execute(sa.select(families)).mappings().all():
        op.execute(
            outbox.insert().values(
                id=str(uuid.uuid4()),
                subject=FAMILY_SAVED,
                payload=dict(row),
                created_at=clock.now(),
            )
        )
