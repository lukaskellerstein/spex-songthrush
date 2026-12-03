"""Applications to join the school, and places that became free."""

import sqlalchemy as sa
from alembic import op

revision = "school_0006"
down_revision = "school_0005"


def _slot(prefix: str) -> list[sa.Column]:
    """Where and when: a teacher, a room and a time span."""
    return [
        sa.Column(f"{prefix}_start", sa.String(5)),
        sa.Column(f"{prefix}_end", sa.String(5)),
        sa.Column(f"{prefix}_teacher_id", sa.String(36), sa.ForeignKey("staff.id")),
        sa.Column(f"{prefix}_room_id", sa.Integer, sa.ForeignKey("rooms.id")),
    ]


def upgrade() -> None:
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id")),
        sa.Column("group_id", sa.Integer, sa.ForeignKey("group_courses.id")),
        sa.Column("days", sa.JSON, nullable=False),
        sa.Column("times", sa.Text, nullable=False),
        sa.Column("plays", sa.Text, nullable=False),
        sa.Column("created_at", sa.Float(precision=53), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("trial_date", sa.Date),
        *_slot("trial"),
        sa.Column("offer_year", sa.Integer, sa.ForeignKey("school_years.year")),
        sa.Column("offer_term", sa.Integer),
        sa.Column("offer_weekday", sa.Integer),
        *_slot("offer"),
        sa.Column("offer_starts_on", sa.Date),
    )
    op.create_table(
        "freed_places",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id")),
        sa.Column("group_id", sa.Integer, sa.ForeignKey("group_courses.id")),
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), nullable=False),
        sa.Column("term", sa.Integer, nullable=False),
        sa.Column("weekday", sa.Integer, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
    )
