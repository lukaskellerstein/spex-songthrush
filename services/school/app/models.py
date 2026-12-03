"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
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


class ApplyAttempt(Base):
    """One accepted public application from an address, for the rate limit."""

    __tablename__ = "apply_attempts"

    id: Mapped[UuidPk]
    address: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
