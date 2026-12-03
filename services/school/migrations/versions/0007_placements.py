"""Placement changes and ends, released make-ups, clashing lesson dates, written rounds.

Upgrades a database with data: make-ups of a lesson the teacher or school cancelled that
are already marked excused become released, so their entitlement is back.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _fk(table: str, column: str, target: str, **kwargs) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", **kwargs
    )


def upgrade() -> None:
    # The weekday the term's lessons are counted on, once the weekly time has changed.
    op.add_column("enrolments", sa.Column("billing_weekday", sa.Integer(), nullable=True))
    op.add_column("enrolments", sa.Column("end_date", sa.Date(), nullable=True))
    op.add_column(
        "reenrolment_rounds",
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "past_slots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("enrolment_id", sa.Uuid(), nullable=True),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.Column("until", sa.Date(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_past_slots"),
        _fk("past_slots", "enrolment_id", "enrolments"),
        _fk("past_slots", "group_id", "class_groups", ondelete="CASCADE"),
        _fk("past_slots", "teacher_id", "teachers"),
        _fk("past_slots", "room_id", "rooms"),
        sa.CheckConstraint(
            "(enrolment_id is null) <> (group_id is null)", name="ck_past_slots_owner"
        ),
        sa.CheckConstraint("weekday between 0 and 6", name="ck_past_slots_weekday"),
    )
    op.create_index("ix_past_slots_enrolment_id", "past_slots", ["enrolment_id"])
    op.create_index("ix_past_slots_group_id", "past_slots", ["group_id"])
    op.create_table(
        "lesson_clashes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("enrolment_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_lesson_clashes"),
        sa.UniqueConstraint("enrolment_id", "date", name="uq_lesson_clashes_enrolment_id"),
        _fk("lesson_clashes", "enrolment_id", "enrolments"),
    )

    # A released make-up was excused and no longer uses the entitlement up.
    op.add_column(
        "lessons",
        sa.Column("released", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.drop_index("uq_lessons_makeup", table_name="lessons")
    op.execute(
        """
        UPDATE lessons AS makeup SET released = true
        FROM lessons AS source
        WHERE makeup.origin = 'makeup' AND makeup.status = 'scheduled'
          AND source.id = makeup.source_lesson_id
          AND source.status = 'cancelled' AND source.cancelled_by IN ('teacher', 'school')
          AND EXISTS (SELECT 1 FROM lesson_students s
                      WHERE s.lesson_id = makeup.id AND s.mark = 'excused')
        """
    )
    op.create_index(
        "uq_lessons_makeup",
        "lessons",
        ["source_lesson_id"],
        unique=True,
        postgresql_where=sa.text("origin = 'makeup' and status = 'scheduled' and not released"),
    )
