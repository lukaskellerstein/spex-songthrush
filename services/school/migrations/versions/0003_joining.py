"""Joining: families, students, applications, trials, group slots, offers, enrolments."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _column(name: str, type_, nullable: bool = False) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable)


def _created_at() -> sa.Column:
    return _column("created_at", sa.DateTime(timezone=True))


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}"
    )


def _index(table: str, column: str) -> None:
    op.create_index(f"ix_{table}_{column}", table, [column])


def _slot_columns() -> list[sa.Column]:
    """Teacher, room and time of day of something that occupies them."""
    return [
        _column("teacher_id", sa.Uuid()),
        _column("room_id", sa.Uuid()),
        _column("starts_at", sa.Time()),
        _column("minutes", sa.Integer()),
    ]


def _slot_constraints(table: str) -> list:
    return [
        _fk(table, "teacher_id", "teachers"),
        _fk(table, "room_id", "rooms"),
        sa.CheckConstraint("minutes >= 1", name=f"ck_{table}_minutes"),
    ]


def _weekly_constraints(table: str) -> list:
    return [
        *_slot_constraints(table),
        _fk(table, "course_id", "courses"),
        _fk(table, "term_id", "terms"),
        sa.CheckConstraint("weekday between 0 and 6", name=f"ck_{table}_weekday"),
    ]


def upgrade() -> None:
    op.create_table(
        "families",
        _id(),
        _column("name", sa.String()),
        _column("parent_name", sa.String()),
        _column("email", sa.String()),
        _column("phone", sa.String()),
        _column("language", sa.String()),
        _column("address", sa.String()),
        _column("status", sa.String()),
        _column("left_at", sa.DateTime(timezone=True), nullable=True),
        _column("version", sa.Integer()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_families"),
        sa.UniqueConstraint("email", name="uq_families_email"),
        sa.CheckConstraint("email = lower(email)", name="ck_families_email"),
        sa.CheckConstraint("language in ('cs', 'en')", name="ck_families_language"),
        sa.CheckConstraint("status in ('active', 'left')", name="ck_families_status"),
    )
    op.create_table(
        "students",
        _id(),
        _column("family_id", sa.Uuid()),
        _column("name", sa.String()),
        _column("birth_date", sa.Date()),
        _column("adult_self", sa.Boolean()),
        _column("photo_consent", sa.Boolean()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_students"),
        _fk("students", "family_id", "families"),
    )
    _index("students", "family_id")
    op.create_table(
        "applications",
        _id(),
        _column("student_id", sa.Uuid()),
        _column("instrument", sa.String(), nullable=True),
        _column("course_id", sa.Uuid(), nullable=True),
        _column("minutes", sa.Integer(), nullable=True),
        _column("days", postgresql.ARRAY(sa.Integer())),
        _column("times", sa.Text()),
        _column("experience", sa.Text()),
        _column("status", sa.String()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_applications"),
        _fk("applications", "student_id", "students"),
        _fk("applications", "course_id", "courses"),
        sa.CheckConstraint(
            "(instrument is null) <> (course_id is null)", name="ck_applications_target"
        ),
        sa.CheckConstraint(
            "status in ('new', 'waiting', 'offered', 'accepted', 'closed')",
            name="ck_applications_status",
        ),
    )
    _index("applications", "student_id")
    op.create_table(
        "trials",
        _id(),
        _column("application_id", sa.Uuid()),
        _column("date", sa.Date()),
        *_slot_columns(),
        _column("cancelled", sa.Boolean()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_trials"),
        _fk("trials", "application_id", "applications"),
        *_slot_constraints("trials"),
    )
    _index("trials", "application_id")
    _index("trials", "date")
    op.create_table(
        "class_groups",
        _id(),
        _column("course_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("weekday", sa.Integer()),
        *_slot_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_class_groups"),
        *_weekly_constraints("class_groups"),
    )
    op.create_table(
        "offers",
        _id(),
        _column("application_id", sa.Uuid()),
        _column("course_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("group_id", sa.Uuid(), nullable=True),
        _column("weekday", sa.Integer()),
        *_slot_columns(),
        _column("start_date", sa.Date()),
        _column("status", sa.String()),
        _column("was_waiting", sa.Boolean()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_offers"),
        _fk("offers", "application_id", "applications"),
        _fk("offers", "group_id", "class_groups"),
        *_weekly_constraints("offers"),
        sa.CheckConstraint(
            "status in ('open', 'accepted', 'declined', 'withdrawn')", name="ck_offers_status"
        ),
    )
    _index("offers", "application_id")
    op.create_index(
        "uq_offers_open",
        "offers",
        ["application_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "enrolments",
        _id(),
        _column("application_id", sa.Uuid()),
        _column("student_id", sa.Uuid()),
        _column("course_id", sa.Uuid()),
        _column("term_id", sa.Uuid()),
        _column("group_id", sa.Uuid(), nullable=True),
        _column("weekday", sa.Integer()),
        *_slot_columns(),
        _column("start_date", sa.Date()),
        _column("status", sa.String()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_enrolments"),
        _fk("enrolments", "application_id", "applications"),
        _fk("enrolments", "student_id", "students"),
        _fk("enrolments", "group_id", "class_groups"),
        *_weekly_constraints("enrolments"),
        sa.CheckConstraint("status in ('active', 'ended')", name="ck_enrolments_status"),
    )
    _index("enrolments", "application_id")
    _index("enrolments", "student_id")
    op.create_table(
        "apply_attempts",
        _id(),
        _column("address", sa.String()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_apply_attempts"),
    )
    op.create_index("ix_apply_attempts_address", "apply_attempts", ["address", "created_at"])
