"""Instruments to rent and their rentals."""

import sqlalchemy as sa
from alembic import op

revision = "school_0012"
down_revision = "school_0011"


def upgrade() -> None:
    op.create_table(
        "rental_instruments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("size", sa.String(10), nullable=False),
        sa.Column("condition", sa.String(10), nullable=False),
    )
    op.create_table(
        "rentals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "rental_instrument_id",
            sa.Integer,
            sa.ForeignKey("rental_instruments.id"),
            nullable=False,
        ),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), nullable=False),
        sa.Column("term", sa.Integer, nullable=False),
        sa.Column("rented_on", sa.Date, nullable=False),
        sa.Column("returned_on", sa.Date),
        sa.Column("returned_condition", sa.String(10)),
        sa.Column("keep", sa.Integer),
        sa.Column("reason", sa.String(500), nullable=False),
    )
