import uuid
from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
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
