"""Concerts: the hall and the teachers of a program for one evening, and what it cancelled."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _fk(table: str, column: str, target: str, **kwargs) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", **kwargs
    )


def upgrade() -> None:
    op.create_table(
        "concerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_concerts"),
        _fk("concerts", "room_id", "rooms"),
        sa.CheckConstraint("minutes >= 1", name="ck_concerts_minutes"),
        sa.CheckConstraint("status in ('planned', 'cancelled')", name="ck_concerts_status"),
    )
    op.create_index("ix_concerts_date", "concerts", ["date"])
    op.create_table(
        "concert_items",
        sa.Column("concert_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("piece", sa.String(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("concert_id", "position", name="pk_concert_items"),
        _fk("concert_items", "concert_id", "concerts"),
        _fk("concert_items", "student_id", "students"),
        _fk("concert_items", "teacher_id", "teachers"),
    )
    op.create_index("ix_concert_items_student_id", "concert_items", ["student_id"])
    op.create_table(
        "concert_cancellations",
        sa.Column("concert_id", sa.Uuid(), nullable=False),
        sa.Column("lesson_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("concert_id", "lesson_id", name="pk_concert_cancellations"),
        _fk("concert_cancellations", "concert_id", "concerts"),
        _fk("concert_cancellations", "lesson_id", "lessons", ondelete="CASCADE"),
    )
