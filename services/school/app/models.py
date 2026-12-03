"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from songthrush_common import clock
from songthrush_common.db import Base, UuidPk


class SchoolYear(Base):
    __tablename__ = "school_years"

    id: Mapped[UuidPk]
    name: Mapped[str] = mapped_column(unique=True)


class Term(Base):
    __tablename__ = "terms"
    __table_args__ = (UniqueConstraint("year_id", "number", name="uq_terms_year_id"),)

    id: Mapped[UuidPk]
    year_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("school_years.id", ondelete="CASCADE"))
    number: Mapped[int]  # 1 | 2
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    event_version: Mapped[int] = mapped_column(default=0)  # of school.term_changed
    published: Mapped[dict | None] = mapped_column(JSONB)  # the last such event


class SchoolBreak(Base):
    __tablename__ = "breaks"

    id: Mapped[UuidPk]
    year_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str]
    starts_on: Mapped[date]
    ends_on: Mapped[date]


class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[UuidPk]
    name: Mapped[str] = mapped_column(unique=True)


class OpeningHours(Base):
    __tablename__ = "opening_hours"

    building_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("buildings.id", ondelete="CASCADE"), primary_key=True
    )
    weekday: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # 0 = Monday
    opens: Mapped[time]
    closes: Mapped[time]


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("building_id", "name", name="uq_rooms_building_id"),)

    id: Mapped[UuidPk]
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"))
    name: Mapped[str]
    capacity: Mapped[int]
    piano: Mapped[bool]
    grand_piano: Mapped[bool]
    drum_kit: Mapped[bool]
    hall: Mapped[bool]


class Course(Base):
    """The catalogue is seeded by migration 0002: 21 individual courses and 7 groups."""

    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("instrument", "minutes", name="uq_courses_instrument"),)

    id: Mapped[UuidPk]
    position: Mapped[int] = mapped_column(unique=True)  # catalogue order
    kind: Mapped[str]  # individual | group
    instrument: Mapped[str | None]  # individual only
    minutes: Mapped[int]
    name_cs: Mapped[str]
    name_en: Mapped[str]
    size_limit: Mapped[int | None]  # groups only
    min_age: Mapped[int | None]
    max_age: Mapped[int | None]


class Price(Base):
    """Whole CZK for one term; no row means "not set"."""

    __tablename__ = "prices"

    year_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("school_years.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    amount: Mapped[int]


class Teacher(Base):
    """Projection of a teacher account of identity; instruments are school's own."""

    __tablename__ = "teachers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # = the account id
    name: Mapped[str]
    email: Mapped[str]
    active: Mapped[bool]
    version: Mapped[int]  # of identity.account_changed
    instruments: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)


class Availability(Base):
    __tablename__ = "availability"

    id: Mapped[UuidPk]
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teachers.id", ondelete="CASCADE"), index=True
    )
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"))
    weekday: Mapped[int]
    starts_at: Mapped[time]
    ends_at: Mapped[time]


# --- joining (migration 0003) ------------------------------------------------------------


class Family(Base):
    __tablename__ = "families"

    id: Mapped[UuidPk]
    name: Mapped[str]
    parent_name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)  # always lower-case
    phone: Mapped[str]
    language: Mapped[str]  # cs | en
    address: Mapped[str]
    status: Mapped[str] = mapped_column(default="active")  # active | left
    left_at: Mapped[datetime | None]
    # A year after leaving; the row stays as a skeleton for the lessons that refer to it.
    erased_at: Mapped[datetime | None]
    stream_cleared_at: Mapped[datetime | None]
    version: Mapped[int] = mapped_column(default=0)  # of school.family_changed
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class Student(Base):
    __tablename__ = "students"

    id: Mapped[UuidPk]
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    name: Mapped[str]
    birth_date: Mapped[date]
    adult_self: Mapped[bool] = mapped_column(default=False)
    photo_consent: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class Application(Base):
    """For an instrument (individual lessons) or a group course, never both."""

    __tablename__ = "applications"

    id: Mapped[UuidPk]
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), index=True)
    instrument: Mapped[str | None]
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id"))
    minutes: Mapped[int | None]  # the length the family would like
    days: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    times: Mapped[str] = mapped_column(Text, default="")
    experience: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(default="new")  # new|waiting|offered|accepted|closed
    created_at: Mapped[datetime] = mapped_column(default=clock.now)  # the queue order


class Slotted:
    """Teacher, room and time of day of something that occupies them."""

    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teachers.id"))
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id"))
    starts_at: Mapped[time]
    minutes: Mapped[int]


# `Trial.date` would hide the type inside the class.
Day = date


class Trial(Slotted, Base):
    __tablename__ = "trials"

    id: Mapped[UuidPk]
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id"), index=True)
    date: Mapped[Day] = mapped_column(index=True)
    cancelled: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class Weekly(Slotted):
    """A weekly time within one term."""

    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("terms.id"))
    weekday: Mapped[int]


class ClassGroup(Weekly, Base):
    """The weekly slot of a group course in one term."""

    __tablename__ = "class_groups"

    id: Mapped[UuidPk]


class Offer(Weekly, Base):
    __tablename__ = "offers"

    id: Mapped[UuidPk]
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id"), index=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_groups.id"))
    start_date: Mapped[date]
    status: Mapped[str] = mapped_column(default="open")  # open|accepted|declined|withdrawn
    was_waiting: Mapped[bool]  # where a withdrawn offer returns the application
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class Enrolment(Weekly, Base):
    __tablename__ = "enrolments"

    id: Mapped[UuidPk]
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), index=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_groups.id"))
    start_date: Mapped[date]
    status: Mapped[str] = mapped_column(default="active")  # active | ended
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    # Whether its lessons were generated once; later only lessons not yet started are added.
    lessons_generated: Mapped[bool] = mapped_column(default=False)
    event_version: Mapped[int] = mapped_column(default=0)  # of school.enrolment_changed
    published: Mapped[dict | None] = mapped_column(JSONB)  # the last such event
    # Set by the first change of weekly time: billing keeps counting on the old weekday.
    billing_weekday: Mapped[int | None]
    end_date: Mapped[date | None]  # the first day without lessons


class PastSlot(Base):
    """A weekly time that applied before `until`, of an individual enrolment or a group.

    The enrolment or group row holds the latest one.
    """

    __tablename__ = "past_slots"

    id: Mapped[UuidPk]
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("enrolments.id"), index=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("class_groups.id", ondelete="CASCADE"), index=True
    )
    until: Mapped[date]
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teachers.id"))
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id"))
    weekday: Mapped[int]
    starts_at: Mapped[time]


class ApplyAttempt(Base):
    """One accepted public application from an address, for the rate limit."""

    __tablename__ = "apply_attempts"

    id: Mapped[UuidPk]
    address: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


# --- lessons (migration 0004) ------------------------------------------------------------


class MakeupTime(Slotted, Base):
    """A free time a teacher offers for make-up lessons."""

    __tablename__ = "makeup_times"

    id: Mapped[UuidPk]
    date: Mapped[Day] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(default="open")  # open | booked | withdrawn
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class Lesson(Slotted, Base):
    """One occupation of a teacher and a room on a date; a group lesson is one row."""

    __tablename__ = "lessons"

    id: Mapped[UuidPk]
    kind: Mapped[str]  # individual | group
    origin: Mapped[str]  # regular | makeup | moved
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("terms.id"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_groups.id"))
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolments.id"))
    date: Mapped[Day] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(default="scheduled")  # scheduled | cancelled
    cancelled_by: Mapped[str | None]  # teacher | school | parent
    cancelled_at: Mapped[datetime | None]
    # A make-up: the missed lesson. A moved lesson: the cancelled one.
    source_lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL")
    )
    makeup_time_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("makeup_times.id"))
    # A make-up of a lesson the teacher or school cancelled, marked excused: it is no
    # longer a booking of that lesson.
    released: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class LessonClash(Base):
    """A date of an enrolment that clashed when its lessons were made, for the office."""

    __tablename__ = "lesson_clashes"
    __table_args__ = (
        UniqueConstraint("enrolment_id", "date", name="uq_lesson_clashes_enrolment_id"),
    )

    id: Mapped[UuidPk]
    enrolment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enrolments.id"))
    date: Mapped[Day]
    code: Mapped[str]  # teacher_busy | room_busy | student_busy
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class LessonStudent(Base):
    __tablename__ = "lesson_students"

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    enrolment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enrolments.id"), index=True)
    mark: Mapped[str | None]  # attended | excused | not_excused
    note: Mapped[str] = mapped_column(Text, default="")
    marked_by: Mapped[str | None]  # parent | staff
    excused_at: Mapped[datetime | None]


class Refund(Base):
    """Money back that became due for one lesson, never twice."""

    __tablename__ = "refunds"

    id: Mapped[UuidPk]
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id"), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"))
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("terms.id"))
    amount: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class MonthLock(Base):
    """A closed month; no lesson dated in it ever changes (INV-3)."""

    __tablename__ = "month_locks"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    closed_at: Mapped[datetime] = mapped_column(default=clock.now)


class FamilyBlock(Base):
    """Projection of `billing.family_block_changed`."""

    __tablename__ = "family_blocks"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blocked: Mapped[bool]
    version: Mapped[int]


class ReenrolmentRound(Base):
    """Confirmation for a term, open until `deadline` inclusive."""

    __tablename__ = "reenrolment_rounds"

    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("terms.id"), primary_key=True)
    deadline: Mapped[date]
    opened_at: Mapped[datetime] = mapped_column(default=clock.now)
    notified_at: Mapped[datetime | None]  # when the families were last written to


class Confirmation(Base):
    """One enrolment's place in the next term, held while pending."""

    __tablename__ = "confirmations"
    __table_args__ = (
        UniqueConstraint("enrolment_id", "term_id", name="uq_confirmations_enrolment_id"),
    )

    id: Mapped[UuidPk]
    enrolment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enrolments.id"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reenrolment_rounds.term_id"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("class_groups.id"))
    status: Mapped[str] = mapped_column(default="pending")  # pending|confirmed|declined|expired
    new_enrolment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("enrolments.id"))
    decided_at: Mapped[datetime | None]


# --- concerts (migration 0006) -----------------------------------------------------------


class Concert(Base):
    """An evening in the hall: it takes the hall and the teachers of its program."""

    __tablename__ = "concerts"

    id: Mapped[UuidPk]
    date: Mapped[Day] = mapped_column(index=True)
    starts_at: Mapped[time]
    minutes: Mapped[int]
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id"))
    title: Mapped[str]
    status: Mapped[str] = mapped_column(default="planned")  # planned | cancelled
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class ConcertItem(Base):
    """One entry of a program."""

    __tablename__ = "concert_items"

    concert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("concerts.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), index=True)
    piece: Mapped[str]
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teachers.id"))


class ConcertCancellation(Base):
    """A lesson cancelled for a concert; it stays cancelled if the concert is not held."""

    __tablename__ = "concert_cancellations"

    concert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("concerts.id"), primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True
    )
