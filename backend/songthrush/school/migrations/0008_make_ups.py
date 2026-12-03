"""Teachers' free times for make-up lessons, and the lessons recorded for money back."""

import sqlalchemy as sa
from alembic import op

revision = "school_0008"
down_revision = "school_0007"


def upgrade() -> None:
    op.create_table(
        "free_times",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("year", sa.Integer, sa.ForeignKey("school_years.year"), nullable=False),
        sa.Column("teacher_id", sa.String(36), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("start", sa.String(5), nullable=False),
        sa.Column("end", sa.String(5), nullable=False),
        sa.Column("room_id", sa.Integer, sa.ForeignKey("rooms.id"), nullable=False),
    )
    op.create_table(
        "money_back",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("lesson_id", sa.Integer, sa.ForeignKey("lessons.id"), nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=False),
        sa.Column("recorded_at", sa.Float(precision=53), nullable=False),
        sa.UniqueConstraint("lesson_id", "student_id"),
    )


def downgrade() -> None:
    op.drop_table("money_back")
    op.drop_table("free_times")
