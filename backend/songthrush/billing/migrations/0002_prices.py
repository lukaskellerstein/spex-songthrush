"""The term prices of each school year."""

import sqlalchemy as sa
from alembic import op

revision = "billing_0002"
down_revision = "billing_0001"


def upgrade() -> None:
    op.create_table(
        "prices",
        sa.Column("year", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("item", sa.String(40), primary_key=True),
        sa.Column("czk", sa.Integer, nullable=False),
    )
