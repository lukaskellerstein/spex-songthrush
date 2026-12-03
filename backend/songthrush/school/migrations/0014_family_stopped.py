"""Whether a family that left has stopped: no sign-in and no messages."""

import sqlalchemy as sa
from alembic import op

revision = "school_0014"
down_revision = "school_0013"


def upgrade() -> None:
    op.add_column(
        "families",
        sa.Column("stopped", sa.Boolean, nullable=False, server_default=sa.false()),
    )
