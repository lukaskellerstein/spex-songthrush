"""Deposits that the office paid back."""

import sqlalchemy as sa
from alembic import op

revision = "billing_0005"
down_revision = "billing_0004"


def upgrade() -> None:
    op.create_table(
        "deposits_paid_back",
        sa.Column("rental_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("paid_on", sa.Date, nullable=False),
    )
