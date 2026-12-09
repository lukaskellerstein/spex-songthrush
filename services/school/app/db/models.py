import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.db import new_metadata
from common.models import Shared, new_id


class Base(DeclarativeBase):
    metadata = new_metadata()


shared = Shared(Base)


class Building(Base):
    __tablename__ = "building"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String, unique=True)


class OpeningHours(Base):
    __tablename__ = "opening_hours"
    __table_args__ = (
        UniqueConstraint("building_id", "weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("opens < closes", name="order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("building.id", ondelete="CASCADE"))
    weekday: Mapped[int]  # 0 = Monday
    opens: Mapped[time]
    closes: Mapped[time]


class Room(Base):
    __tablename__ = "room"
    __table_args__ = (UniqueConstraint("building_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("building.id"))
    name: Mapped[str] = mapped_column(String)
    capacity: Mapped[int]
    has_piano: Mapped[bool] = mapped_column(default=False)
    has_grand: Mapped[bool] = mapped_column(default=False)
    is_drum_room: Mapped[bool] = mapped_column(default=False)
    is_hall: Mapped[bool] = mapped_column(default=False)


class SchoolYear(Base):
    __tablename__ = "school_year"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    label: Mapped[str] = mapped_column(String, unique=True)


class Term(Base):
    __tablename__ = "term"
    __table_args__ = (
        UniqueConstraint("school_year_id", "number"),
        CheckConstraint("number IN (1, 2)", name="number"),
        CheckConstraint("first_day < last_day", name="order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    school_year_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("school_year.id"))
    number: Mapped[int]
    first_day: Mapped[date]
    last_day: Mapped[date]
    confirm_by: Mapped[date | None]


class ClosedDay(Base):
    __tablename__ = "closed_day"
    __table_args__ = (
        UniqueConstraint("school_year_id", "day"),
        CheckConstraint("kind IN ('holiday', 'break')", name="kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    school_year_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("school_year.id"))
    day: Mapped[date]
    kind: Mapped[str] = mapped_column(String)
    name_cs: Mapped[str] = mapped_column(String)
    name_en: Mapped[str] = mapped_column(String)


INSTRUMENTS = ("piano", "violin", "cello", "guitar", "flute", "drums", "singing")


class Course(Base):
    __tablename__ = "course"
    __table_args__ = (
        CheckConstraint("kind IN ('individual', 'group')", name="kind"),
        CheckConstraint(
            "kind <> 'individual' OR (minutes IN (30, 45, 60) AND instrument IS NOT NULL)",
            name="individual",
        ),
        CheckConstraint("minutes BETWEEN 15 AND 240", name="minutes"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String)
    instrument: Mapped[str | None] = mapped_column(String)
    level: Mapped[int | None]
    name_cs: Mapped[str] = mapped_column(String)
    name_en: Mapped[str] = mapped_column(String)
    minutes: Mapped[int]


class Teacher(Base):
    __tablename__ = "teacher"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String, default="")
    active: Mapped[bool] = mapped_column(default=True)


class Availability(Base):
    __tablename__ = "availability"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("starts < ends", name="order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teacher.id", ondelete="CASCADE"), index=True
    )
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("building.id"))
    weekday: Mapped[int]
    starts: Mapped[time]
    ends: Mapped[time]


class Family(Base):
    __tablename__ = "family"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    language: Mapped[str] = mapped_column(String(2), default="cs")
    left_on: Mapped[date | None]
    erased_at: Mapped[datetime | None]
    # Made by a summer course sign-up: leaves by itself unless it also joins the school.
    came_for_summer: Mapped[bool] = mapped_column(default=False, server_default=text("false"))


class Contact(Base):
    __tablename__ = "contact"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    family_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("family.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String)
    # An email address belongs to one family only.
    email: Mapped[str] = mapped_column(String, unique=True)
    phone: Mapped[str] = mapped_column(String, default="")


class Student(Base):
    __tablename__ = "student"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("family.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    birth_date: Mapped[date]
    # No answer counts as no (FR-043).
    photo_consent: Mapped[bool] = mapped_column(default=False)
    plays: Mapped[str] = mapped_column(String, default="")


# Timetable. Clashes of teacher, room and student are also refused by exclusion constraints
# (migration school_timetable).
class Group(Base):
    __tablename__ = "course_group"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("size_limit >= 1 AND min_age <= max_age", name="limits"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("course.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("term.id"), index=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teacher.id"))
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    weekday: Mapped[int]
    start: Mapped[time]
    size_limit: Mapped[int]
    min_age: Mapped[int]
    max_age: Mapped[int]


# Offered and awaiting enrolments hold their time like active ones.
ENROLMENT_STATES = ("offered", "active", "ended", "awaiting_confirmation", "lapsed")


class Enrolment(Base):
    __tablename__ = "enrolment"
    __table_args__ = (
        CheckConstraint(
            "state IN ('offered', 'active', 'ended', 'awaiting_confirmation', 'lapsed')",
            name="state",
        ),
        CheckConstraint(
            "group_id IS NOT NULL OR (teacher_id IS NOT NULL AND room_id IS NOT NULL "
            "AND weekday IS NOT NULL AND start IS NOT NULL)",
            name="has_time",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("course.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("term.id"), index=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("course_group.id"))
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teacher.id"))
    room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("room.id"))
    weekday: Mapped[int | None]
    start: Mapped[time | None]
    starts_on: Mapped[date]
    ends_on: Mapped[date | None]
    state: Mapped[str] = mapped_column(String)
    previous_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolment.id"))
    invoiced: Mapped[bool] = mapped_column(default=False)


class Lesson(Base):
    __tablename__ = "lesson"
    __table_args__ = (
        CheckConstraint("kind IN ('regular', 'trial', 'makeup')", name="kind"),
        CheckConstraint(
            "state IN ('planned', 'cancelled_teacher', 'cancelled_school', 'moved')", name="state"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String, default="regular")
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("term.id"), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("course.id"))
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teacher.id"), index=True)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    day: Mapped[date] = mapped_column(index=True)
    start: Mapped[time]
    minutes: Mapped[int]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolment.id"), index=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("course_group.id"), index=True)
    state: Mapped[str] = mapped_column(String, default="planned")
    moved_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lesson.id"))


MARKS = ("attended", "excused", "not_excused", "cancelled_teacher", "cancelled_school")


class Participant(Base):
    __tablename__ = "participant"
    __table_args__ = (
        # One mark per student and lesson.
        UniqueConstraint("lesson_id", "student_id"),
        CheckConstraint(
            "mark IN ('attended', 'excused', 'not_excused', 'cancelled_teacher', "
            "'cancelled_school')",
            name="mark",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lesson.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolment.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(default=True)  # false once the lesson is cancelled
    mark: Mapped[str | None] = mapped_column(String)
    note: Mapped[str] = mapped_column(String, default="")
    marked_by: Mapped[uuid.UUID | None]


class Application(Base):
    """Held unconfirmed until the parent opens the link; family and student come then (R4)."""

    __tablename__ = "application"
    __table_args__ = (
        CheckConstraint(
            "state IN ('unconfirmed', 'new', 'trial_booked', 'waiting', 'offered', 'accepted', "
            "'declined', 'withdrawn')",
            name="state",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    child_name: Mapped[str] = mapped_column(String)
    birth_date: Mapped[date]
    experience: Mapped[str] = mapped_column(String, default="")
    contact_name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, index=True)
    phone: Mapped[str] = mapped_column(String, default="")
    language: Mapped[str] = mapped_column(String(2))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("course.id"))
    preferred_times: Mapped[str] = mapped_column(String)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String, default="unconfirmed", index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    family_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("family.id"), index=True)
    student_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("student.id"))
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolment.id"))
    trial_lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lesson.id", ondelete="SET NULL")
    )


class Excuse(Base):
    __tablename__ = "excuse"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participant.id", ondelete="CASCADE"), unique=True
    )
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    in_time: Mapped[bool]


class MakeupOffer(Base):
    """A free time a teacher offers; while free it occupies the teacher and the room."""

    __tablename__ = "makeup_offer"
    __table_args__ = (CheckConstraint("state IN ('free', 'booked', 'withdrawn')", name="state"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teacher.id"), index=True)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("term.id"))
    day: Mapped[date] = mapped_column(index=True)
    start: Mapped[time]
    minutes: Mapped[int]
    state: Mapped[str] = mapped_column(String, default="free")


class MakeupBooking(Base):
    __tablename__ = "makeup_booking"
    __table_args__ = (
        CheckConstraint("state IN ('booked', 'held', 'returned', 'forfeited')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("makeup_offer.id"))
    original_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("participant.id"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    # Gone when the parent cancelled in time and the lesson was removed.
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lesson.id", ondelete="SET NULL"), index=True
    )
    booked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String, default="booked")


class MakeupExpiry(Base):
    """Enrolments already reported to billing for money back."""

    __tablename__ = "makeup_expiry"

    enrolment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enrolment.id"), primary_key=True)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FamilyBlock(Base):
    """Copy from billing: no make-up bookings while an invoice is long unpaid (FR-033)."""

    __tablename__ = "family_block"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blocked: Mapped[bool]


class MonthLock(Base):
    """A month handed over to pay: its lessons and marks no longer change."""

    __tablename__ = "month_lock"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # yyyy-mm
    locked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # What was counted, ids and numbers only, so that asking again gives the same.
    lessons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class Concert(Base):
    """A concert evening in the hall (FR-050). Booked once confirmed."""

    __tablename__ = "concert"
    __table_args__ = (
        CheckConstraint("state IN ('draft', 'confirmed')", name="state"),
        CheckConstraint("starts < ends", name="order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    day: Mapped[date] = mapped_column(index=True)
    starts: Mapped[time]
    ends: Mapped[time]
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    state: Mapped[str] = mapped_column(String, default="draft")


class ConcertItem(Base):
    __tablename__ = "concert_item"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    concert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("concert.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    piece: Mapped[str] = mapped_column(String)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teacher.id"))


class SummerCourse(Base):
    """Five mornings outside the terms, paid by card (specs/003-summer-course)."""

    __tablename__ = "summer_course"
    __table_args__ = (
        CheckConstraint(
            "state IN ('draft', 'published', 'going_ahead', 'cancelled')", name="state"
        ),
        CheckConstraint("cancel_reason IN ('too_few', 'school')", name="cancel_reason"),
        CheckConstraint("min_age <= max_age AND min_children <= max_children", name="limits"),
        CheckConstraint("price > 0", name="price"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    name_cs: Mapped[str] = mapped_column(String)
    name_en: Mapped[str] = mapped_column(String)
    description_cs: Mapped[str] = mapped_column(String, default="")
    description_en: Mapped[str] = mapped_column(String, default="")
    first_day: Mapped[date]
    start: Mapped[time]
    minutes: Mapped[int] = mapped_column(default=180)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teacher.id"))
    min_age: Mapped[int] = mapped_column(default=7)
    max_age: Mapped[int] = mapped_column(default=12)
    min_children: Mapped[int] = mapped_column(default=6)
    max_children: Mapped[int] = mapped_column(default=12)
    price: Mapped[int | None]  # whole CZK
    state: Mapped[str] = mapped_column(String, default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String)


class SummerSession(Base):
    """One morning. It occupies the teacher and the room like a lesson."""

    __tablename__ = "summer_session"
    __table_args__ = (UniqueConstraint("course_id", "day"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("summer_course.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(index=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teacher.id"))
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room.id"))
    start: Mapped[time]
    minutes: Mapped[int]


class SummerBooking(Base):
    __tablename__ = "summer_booking"
    __table_args__ = (
        CheckConstraint(
            "state IN ('held', 'booked', 'given_up', 'cancelled', 'lapsed', 'refused')",
            name="state",
        ),
        Index(
            "uq_summer_booking_live",
            "course_id",
            "student_id",
            unique=True,
            postgresql_where=text("state IN ('held', 'booked')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("summer_course.id"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student.id"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("family.id"), index=True)
    state: Mapped[str] = mapped_column(String, default="held")
    hold_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    amount: Mapped[int | None]  # what was paid
    payment_id: Mapped[uuid.UUID | None]  # billing's
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SummerSignup(Base):
    """A visitor's address, held until the link sent to it is used (research S5)."""

    __tablename__ = "summer_signup"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    contact_name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, index=True)
    phone: Mapped[str] = mapped_column(String, default="")
    language: Mapped[str] = mapped_column(String(2))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("summer_course.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    family_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("family.id"), index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
