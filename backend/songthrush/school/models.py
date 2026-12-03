from datetime import date
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from songthrush.common.db import Base


class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    # [{"weekday": 0 (Monday) to 6, "opens": "13:00", "closes": "20:00"}]
    hours: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("building_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"))
    name: Mapped[str] = mapped_column(String(200))
    piano: Mapped[bool] = mapped_column(Boolean)
    grand_piano: Mapped[bool] = mapped_column(Boolean)
    drum_room: Mapped[bool] = mapped_column(Boolean)
    size: Mapped[int] = mapped_column(Integer)  # how many people it holds


class SchoolYear(Base):
    __tablename__ = "school_years"

    # The calendar year in which it starts: 2026 is 2026/27.
    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    term1_start: Mapped[date] = mapped_column(Date)
    term1_end: Mapped[date] = mapped_column(Date)
    term2_start: Mapped[date] = mapped_column(Date)
    term2_end: Mapped[date] = mapped_column(Date)
    # [{"name": "...", "start": "2026-10-29", "end": "2026-10-30"}], both days included
    breaks: Mapped[list[dict[str, str]]] = mapped_column(JSON)


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Staff(Base):
    """A staff account, as identity told it, and what school knows about a teacher."""

    __tablename__ = "staff"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # the account id
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean)
    phone: Mapped[str] = mapped_column(String(50))
    instruments: Mapped[list[int]] = mapped_column(JSON)  # ids of instruments
    groups: Mapped[list[int]] = mapped_column(JSON)  # ids of group courses
    # [{"building_id": 1, "weekday": 0, "start": "14:00", "end": "18:00"}]
    hours: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class Family(Base):
    __tablename__ = "families"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[str] = mapped_column(String(36), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50))
    language: Mapped[str] = mapped_column(String(2))  # cs, en
    left_on: Mapped[date | None] = mapped_column(Date)


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"))
    name: Mapped[str] = mapped_column(String(200))
    birth_date: Mapped[date] = mapped_column(Date)
    photo: Mapped[bool] = mapped_column(Boolean)  # yes to concert photos


class GroupCourse(Base):
    __tablename__ = "group_courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(20))  # theory, songbirds, ensemble
    level: Mapped[int | None] = mapped_column(Integer)
    min_age: Mapped[int] = mapped_column(Integer)
    max_age: Mapped[int] = mapped_column(Integer)
    size_limit: Mapped[int] = mapped_column(Integer)
    length_minutes: Mapped[int] = mapped_column(Integer)
