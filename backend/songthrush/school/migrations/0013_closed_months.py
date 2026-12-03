"""Closed months, and trial lessons that a later trial replaced."""

import sqlalchemy as sa
from alembic import op

revision = "school_0013"
down_revision = "school_0012"


def upgrade() -> None:
    op.create_table(
        "closed_months",
        sa.Column("year", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("month", sa.Integer, primary_key=True, autoincrement=False),
    )
    op.create_table(
        "past_trials",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("end", sa.String(5), nullable=False),
    )
