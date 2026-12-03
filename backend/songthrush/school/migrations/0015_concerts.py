"""Concerts and their programs."""

import sqlalchemy as sa
from alembic import op

revision = "school_0015"
down_revision = "school_0014"


def upgrade() -> None:
    op.create_table(
        "concerts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("end", sa.String(5), nullable=False),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
    )
    op.create_table(
        "concert_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("concert_id", sa.Integer, sa.ForeignKey("concerts.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("piece", sa.String(200), nullable=False),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
    )
