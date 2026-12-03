"""Confirming the places for the next term."""

import sqlalchemy as sa
from alembic import op

revision = "school_0009"
down_revision = "school_0008"


def upgrade() -> None:
    op.create_table(
        "confirmation_rounds",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), nullable=False),
        sa.Column("term", sa.Integer, nullable=False),
        sa.Column("last_date", sa.Date, nullable=False),
        sa.Column("released", sa.Boolean, nullable=False),
        sa.UniqueConstraint("year", "term"),
    )
    op.create_table(
        "confirmation_answers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("round_id", sa.Integer, sa.ForeignKey("confirmation_rounds.id"), nullable=False),
        sa.Column("weekly_id", sa.Integer, nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("confirmed", sa.Boolean, nullable=False),
        sa.UniqueConstraint("round_id", "weekly_id", "student_id"),
    )


def downgrade() -> None:
    op.drop_table("confirmation_answers")
    op.drop_table("confirmation_rounds")
