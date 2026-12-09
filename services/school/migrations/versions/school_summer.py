"""school_summer

Revision ID: school_summer
Revises: school_concerts
"""

import sqlalchemy as sa
from alembic import op

revision = "school_summer"
down_revision = "school_concerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "family",
        sa.Column("came_for_summer", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_table(
        "summer_course",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name_cs", sa.String(), nullable=False),
        sa.Column("name_en", sa.String(), nullable=False),
        sa.Column("description_cs", sa.String(), nullable=False),
        sa.Column("description_en", sa.String(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("start", sa.Time(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=True),
        sa.Column("min_age", sa.Integer(), nullable=False),
        sa.Column("max_age", sa.Integer(), nullable=False),
        sa.Column("min_children", sa.Integer(), nullable=False),
        sa.Column("max_children", sa.Integer(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(), nullable=True),
        sa.CheckConstraint(
            "state IN ('draft', 'published', 'going_ahead', 'cancelled')",
            name=op.f("ck_summer_course_state"),
        ),
        sa.CheckConstraint(
            "cancel_reason IN ('too_few', 'school')", name=op.f("ck_summer_course_cancel_reason")
        ),
        sa.CheckConstraint(
            "min_age <= max_age AND min_children <= max_children",
            name=op.f("ck_summer_course_limits"),
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_summer_course_price")),
        sa.ForeignKeyConstraint(
            ["room_id"], ["room.id"], name=op.f("fk_summer_course_room_id_room")
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"], ["teacher.id"], name=op.f("fk_summer_course_teacher_id_teacher")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_course")),
    )
    op.create_table(
        "summer_session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("start", sa.Time(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["summer_course.id"],
            name=op.f("fk_summer_session_course_id_summer_course"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"], ["teacher.id"], name=op.f("fk_summer_session_teacher_id_teacher")
        ),
        sa.ForeignKeyConstraint(
            ["room_id"], ["room.id"], name=op.f("fk_summer_session_room_id_room")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_session")),
        sa.UniqueConstraint("course_id", "day", name=op.f("uq_summer_session_course_id")),
    )
    op.create_index(op.f("ix_summer_session_day"), "summer_session", ["day"])
    op.create_table(
        "summer_booking",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state IN ('held', 'booked', 'given_up', 'cancelled', 'lapsed', 'refused')",
            name=op.f("ck_summer_booking_state"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["summer_course.id"],
            name=op.f("fk_summer_booking_course_id_summer_course"),
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student.id"], name=op.f("fk_summer_booking_student_id_student")
        ),
        sa.ForeignKeyConstraint(
            ["family_id"], ["family.id"], name=op.f("fk_summer_booking_family_id_family")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_booking")),
    )
    op.create_index(op.f("ix_summer_booking_course_id"), "summer_booking", ["course_id"])
    op.create_index(op.f("ix_summer_booking_student_id"), "summer_booking", ["student_id"])
    op.create_index(op.f("ix_summer_booking_family_id"), "summer_booking", ["family_id"])
    op.create_index(
        "uq_summer_booking_live",
        "summer_booking",
        ["course_id", "student_id"],
        unique=True,
        postgresql_where=sa.text("state IN ('held', 'booked')"),
    )
    op.create_table(
        "summer_signup",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("contact_name", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["summer_course.id"],
            name=op.f("fk_summer_signup_course_id_summer_course"),
        ),
        sa.ForeignKeyConstraint(
            ["family_id"], ["family.id"], name=op.f("fk_summer_signup_family_id_family")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summer_signup")),
    )
    op.create_index(op.f("ix_summer_signup_email"), "summer_signup", ["email"])
    op.create_index(op.f("ix_summer_signup_family_id"), "summer_signup", ["family_id"])
    # The mornings of a month handed over to pay no longer change, like its lessons.
    op.execute(
        "CREATE TRIGGER summer_session_month_lock BEFORE INSERT OR UPDATE OR DELETE "
        "ON summer_session FOR EACH ROW EXECUTE FUNCTION lesson_month_lock()"
    )


def downgrade() -> None:
    op.drop_table("summer_signup")
    op.drop_table("summer_booking")
    op.drop_table("summer_session")
    op.drop_table("summer_course")
    op.drop_column("family", "came_for_summer")
