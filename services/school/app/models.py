"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid
from datetime import date, time

from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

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
