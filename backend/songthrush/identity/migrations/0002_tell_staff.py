"""Tell the other services about the staff accounts that were made before they listened."""

import uuid

import sqlalchemy as sa
from alembic import op

from songthrush.common import clock
from songthrush.common.fields import ACCOUNT_SAVED

revision = "identity_0002"
down_revision = "identity_0001"


def upgrade() -> None:
    accounts = sa.table(
        "accounts",
        *[sa.column(name) for name in ("id", "email", "name", "role")],
        sa.column("active", sa.Boolean),
    )
    outbox = sa.table(
        "event_outbox",
        sa.column("id"),
        sa.column("subject"),
        sa.column("payload", sa.JSON),
        sa.column("created_at"),
    )
    staff = op.get_bind().execute(sa.select(accounts).where(accounts.c.role != "parent"))
    for row in staff.mappings().all():
        op.execute(
            outbox.insert().values(
                id=str(uuid.uuid4()),
                subject=ACCOUNT_SAVED,
                payload=dict(row),
                created_at=clock.now(),
            )
        )
