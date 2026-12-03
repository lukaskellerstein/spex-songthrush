"""The timetable: weekly lessons, places in them and dated lessons."""

import sqlalchemy as sa
from alembic import op

revision = "school_0004"
down_revision = "school_0003"


def upgrade() -> None:
    op.add_column(
        "instruments", sa.Column("needs", sa.String(10), nullable=False, server_default="none")
    )
    op.execute("update instruments set needs = 'piano' where name = 'Klavír'")
    op.execute("update instruments set needs = 'drums' where name = 'Bicí'")
    op.create_table(
        "weekly_lessons",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), nullable=False),
        sa.Column("term", sa.Integer, nullable=False),
        sa.Column("weekday", sa.Integer, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("end", sa.String(5), nullable=False),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id")),
        sa.Column("group_id", sa.Integer, sa.ForeignKey("group_courses.id")),
    )
    op.create_table(
        "places",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("weekly_id", sa.Integer, sa.ForeignKey("weekly_lessons.id"), nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("starts_on", sa.Date, nullable=False),
        sa.UniqueConstraint("weekly_id", "student_id"),
    )
    op.create_table(
        "lessons",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("weekly_id", sa.Integer, sa.ForeignKey("weekly_lessons.id"), nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("end", sa.String(5), nullable=False),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("moved_from", sa.Date),
        sa.Column("makeup_for", sa.Integer, sa.ForeignKey("lessons.id")),
    )
    op.create_table(
        "lesson_students",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("lesson_id", sa.Integer, sa.ForeignKey("lessons.id"), nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("mark", sa.String(20)),
        sa.Column("note", sa.Text, nullable=False),
        sa.UniqueConstraint("lesson_id", "student_id"),
    )
