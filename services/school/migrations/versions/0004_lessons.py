"""Lessons: dated rows, attendance, make-up times, refunds, month locks and re-enrolment."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# The time a lesson occupies, as a range of school wall-clock moments (half open).
_RANGE = "tsrange(date + starts_at, date + starts_at + make_interval(mins => minutes))"


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _column(name: str, type_, nullable: bool = False, **kwargs) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable, **kwargs)


def _fk(table: str, column: str, target: str, **kwargs) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", **kwargs
    )


def _one_of(table: str, column: str, *values: str) -> sa.CheckConstraint:
    quoted = ", ".join(f"'{value}'" for value in values)
    return sa.CheckConstraint(f"{column} in ({quoted})", name=f"ck_{table}_{column}")


def _slot(table: str) -> list:
    """Teacher, room, date and time of day of something that occupies them."""
    return [
        _column("teacher_id", sa.Uuid()),
        _column("room_id", sa.Uuid()),
        _column("date", sa.Date()),
        _column("starts_at", sa.Time()),
        _column("minutes", sa.Integer()),
        _fk(table, "teacher_id", "teachers"),
        _fk(table, "room_id", "rooms"),
        sa.CheckConstraint("minutes >= 1", name=f"ck_{table}_minutes"),
    ]


def _unique(name: str, columns: list[str], where: str) -> None:
    op.create_index(name, "lessons", columns, unique=True, postgresql_where=sa.text(where))


def upgrade() -> None:
    # Lets an exclusion constraint compare ids with "=" beside a range overlap.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "makeup_times",
        _id(),
        *_slot("makeup_times"),
        _column("status", sa.String()),
        _column("created_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_makeup_times"),
        _one_of("makeup_times", "status", "open", "booked", "withdrawn"),
    )
    op.create_index("ix_makeup_times_date", "makeup_times", ["date"])
    op.create_table(
        "lessons",
        _id(),
        _column("kind", sa.String()),
        _column("origin", sa.String()),
        _column("course_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("group_id", sa.Uuid(), nullable=True),
        _column("enrolment_id", sa.Uuid(), nullable=True),
        *_slot("lessons"),
        _column("status", sa.String()),
        _column("cancelled_by", sa.String(), nullable=True),
        _column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        _column("source_lesson_id", sa.Uuid(), nullable=True),
        _column("makeup_time_id", sa.Uuid(), nullable=True),
        _column("created_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_lessons"),
        _fk("lessons", "course_id", "courses"),
        _fk("lessons", "term_id", "terms"),
        _fk("lessons", "group_id", "class_groups"),
        _fk("lessons", "enrolment_id", "enrolments"),
        _fk("lessons", "source_lesson_id", "lessons", ondelete="SET NULL"),
        _fk("lessons", "makeup_time_id", "makeup_times"),
        _one_of("lessons", "kind", "individual", "group"),
        _one_of("lessons", "origin", "regular", "makeup", "moved"),
        _one_of("lessons", "status", "scheduled", "cancelled"),
        _one_of("lessons", "cancelled_by", "teacher", "school", "parent"),
        sa.CheckConstraint(
            "(status = 'cancelled') = (cancelled_by is not null)", name="ck_lessons_cancelled"
        ),
    )
    for column in ("date", "enrolment_id", "group_id", "source_lesson_id"):
        op.create_index(f"ix_lessons_{column}", "lessons", [column])
    _unique("uq_lessons_enrolment_date", ["enrolment_id", "date"],
            "origin = 'regular' and group_id is null")
    _unique("uq_lessons_group_date", ["group_id", "date"], "origin = 'regular'")
    _unique("uq_lessons_moved", ["source_lesson_id"], "origin = 'moved'")
    _unique("uq_lessons_makeup", ["source_lesson_id"],
            "origin = 'makeup' and status = 'scheduled'")
    # The back stop of the placement checks (AD-8): travel and students are checked there.
    for who in ("teacher", "room"):
        op.execute(
            f"ALTER TABLE lessons ADD CONSTRAINT ex_lessons_{who} EXCLUDE USING gist "
            f"({who}_id WITH =, {_RANGE} WITH &&) WHERE (status = 'scheduled')"
        )
    op.create_table(
        "lesson_students",
        _column("lesson_id", sa.Uuid()),
        _column("student_id", sa.Uuid()),
        _column("enrolment_id", sa.Uuid()),
        _column("mark", sa.String(), nullable=True),
        _column("note", sa.Text()),
        _column("marked_by", sa.String(), nullable=True),
        _column("excused_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("lesson_id", "student_id", name="pk_lesson_students"),
        _fk("lesson_students", "lesson_id", "lessons", ondelete="CASCADE"),
        _fk("lesson_students", "student_id", "students"),
        _fk("lesson_students", "enrolment_id", "enrolments"),
        _one_of("lesson_students", "mark", "attended", "excused", "not_excused"),
        _one_of("lesson_students", "marked_by", "parent", "staff"),
    )
    for column in ("student_id", "enrolment_id"):
        op.create_index(f"ix_lesson_students_{column}", "lesson_students", [column])
    op.create_table(
        "refunds",
        _id(),
        _column("lesson_id", sa.Uuid()),
        _column("family_id", sa.Uuid()),
        _column("student_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("amount", sa.Integer()),
        _column("created_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_refunds"),
        sa.UniqueConstraint("lesson_id", name="uq_refunds_lesson_id"),
        _fk("refunds", "lesson_id", "lessons"),
        _fk("refunds", "family_id", "families"),
        _fk("refunds", "student_id", "students"),
        _fk("refunds", "term_id", "terms"),
    )
    op.create_table(
        "month_locks",
        _column("month", sa.String(7)),
        _column("closed_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("month", name="pk_month_locks"),
    )
    op.create_table(
        "family_blocks",
        _column("family_id", sa.Uuid()),
        _column("blocked", sa.Boolean()),
        _column("version", sa.Integer()),
        sa.PrimaryKeyConstraint("family_id", name="pk_family_blocks"),
    )
    op.create_table(
        "reenrolment_rounds",
        _column("term_id", sa.Uuid()),
        _column("deadline", sa.Date()),
        _column("opened_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("term_id", name="pk_reenrolment_rounds"),
        _fk("reenrolment_rounds", "term_id", "terms"),
    )
    op.create_table(
        "confirmations",
        _id(),
        _column("enrolment_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("group_id", sa.Uuid(), nullable=True),
        _column("status", sa.String()),
        _column("new_enrolment_id", sa.Uuid(), nullable=True),
        _column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_confirmations"),
        sa.UniqueConstraint("enrolment_id", "term_id", name="uq_confirmations_enrolment_id"),
        _fk("confirmations", "enrolment_id", "enrolments"),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["reenrolment_rounds.term_id"],
            name="fk_confirmations_term_id_reenrolment_rounds",
        ),
        _fk("confirmations", "group_id", "class_groups"),
        _fk("confirmations", "new_enrolment_id", "enrolments"),
        _one_of("confirmations", "status", "pending", "confirmed", "declined", "expired"),
    )
    op.add_column(
        "enrolments",
        _column("lessons_generated", sa.Boolean(), server_default=sa.false()),
    )
    op.add_column("enrolments", _column("event_version", sa.Integer(), server_default="0"))
    op.add_column("enrolments", _column("published", postgresql.JSONB(), nullable=True))
