"""What billing says each family has not paid."""

import sqlalchemy as sa
from alembic import op

revision = "school_0011"
down_revision = "school_0010"


def upgrade() -> None:
    op.create_table(
        "debts",
        sa.Column("family_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("oldest_due", sa.Date, nullable=False),
    )
