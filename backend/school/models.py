from datetime import date

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.web import new_id


class Base(DeclarativeBase):
    pass


def pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def ref(target: str, **kw) -> Mapped[str]:
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kw)


class Building(Base):
    __tablename__ = "buildings"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(100))


class OpeningHours(Base):
    __tablename__ = "opening_hours"
    id: Mapped[str] = pk()
    building_id: Mapped[str] = ref("buildings.id")
    weekday: Mapped[int]  # 0 is Monday
    start: Mapped[int]
    end: Mapped[int]


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[str] = pk()
    building_id: Mapped[str] = ref("buildings.id")
    name: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int]
    has_piano: Mapped[bool] = mapped_column(default=False)
    has_grand: Mapped[bool] = mapped_column(default=False)
    is_drum: Mapped[bool] = mapped_column(default=False)


class SchoolYear(Base):
    __tablename__ = "school_years"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(20), unique=True)


class Term(Base):
    __tablename__ = "terms"
    id: Mapped[str] = pk()
    year_id: Mapped[str] = ref("school_years.id")
    number: Mapped[int]
    start: Mapped[date]
    end: Mapped[date]


class Closure(Base):
    """A public holiday or a school break: no lessons on these days."""

    __tablename__ = "closures"
    id: Mapped[str] = pk()
    year_id: Mapped[str] = ref("school_years.id")
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))  # holiday | break
    start: Mapped[date]
    end: Mapped[date]


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[str] = pk()
    kind: Mapped[str] = mapped_column(String(10))  # individual | group
    name_cs: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    instrument: Mapped[str | None] = mapped_column(String(20))
    # Courses with the same price group share a price.
    price_group: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int | None]  # group courses only
    size_limit: Mapped[int | None]
    min_age: Mapped[int | None]
    max_age: Mapped[int | None]


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("year_id", "price_group", "minutes"),)
    id: Mapped[str] = pk()
    year_id: Mapped[str] = ref("school_years.id")
    price_group: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int]
    amount: Mapped[int]  # whole CZK for one term


class Teacher(Base):
    """The id is the id of the teacher's account in identity."""

    __tablename__ = "teachers"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    active: Mapped[bool] = mapped_column(default=True)


class TeacherCourse(Base):
    __tablename__ = "teacher_courses"
    __table_args__ = (UniqueConstraint("teacher_id", "course_id", "building_id"),)
    id: Mapped[str] = pk()
    teacher_id: Mapped[str] = ref("teachers.id")
    course_id: Mapped[str] = ref("courses.id")
    building_id: Mapped[str] = ref("buildings.id")


class Availability(Base):
    __tablename__ = "availability"
    id: Mapped[str] = pk()
    teacher_id: Mapped[str] = ref("teachers.id")
    building_id: Mapped[str] = ref("buildings.id")
    weekday: Mapped[int]
    start: Mapped[int]
    end: Mapped[int]


class Family(Base):
    __tablename__ = "families"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2), default="cs")
    left_on: Mapped[date | None]
    # Set by billing: invoices long unpaid, so no new make-up bookings.
    blocked: Mapped[bool] = mapped_column(default=False)


class Parent(Base):
    """The id is also the id of the parent's account in identity."""

    __tablename__ = "parents"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("families.id")
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str] = mapped_column(String(30), default="")


class Student(Base):
    __tablename__ = "students"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("families.id")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date]
    photo_consent: Mapped[bool | None]  # None: not answered yet
