"""When a family was erased, and when the stream was last cleared of it."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("erased_at", "stream_cleared_at"):
        op.add_column("families", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
