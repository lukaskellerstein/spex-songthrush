"""The terms whose invoices were sent, and what billing was last told."""

import sqlalchemy as sa
from alembic import op

revision = "school_0010"
down_revision = "school_0009"


def upgrade() -> None:
    op.create_table(
        "invoice_runs",
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), primary_key=True),
        sa.Column("term", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("sent_on", sa.Date, nullable=False),
    )
    op.create_table(
        "billing_told",
        sa.Column("family_id", sa.Integer, sa.ForeignKey("families.id"), primary_key=True),
        sa.Column("facts", sa.JSON, nullable=False),
    )
