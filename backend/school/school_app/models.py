from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from st_common.db import make_base, new_id

Base = make_base()

INSTRUMENTS = ["piano", "violin", "cello", "guitar", "flute", "drums", "singing"]
GROUP_KINDS = ["theory", "songbirds", "ensemble"]
DURATIONS = [30, 45, 60]


def pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def ref(target: str, **kw) -> Mapped:
    return mapped_column(String(36), ForeignKey(target, ondelete=kw.pop("ondelete", None)), index=True, **kw)


class Building(Base):
    __tablename__ = "buildings"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(100), unique=True)
    hours: Mapped[dict] = mapped_column(JSON)  # {"0": [from_minute, to_minute]}, 0 = Monday


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("building_id", "name"),)
    id: Mapped[str] = pk()
    building_id: Mapped[str] = ref("buildings.id")
    name: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int]
    has_piano: Mapped[bool] = mapped_column(default=False)
    grand_piano: Mapped[bool] = mapped_column(default=False)
    drum_room: Mapped[bool] = mapped_column(default=False)
    is_hall: Mapped[bool] = mapped_column(default=False)
    building: Mapped[Building] = relationship(lazy="joined")


class Term(Base):
    __tablename__ = "terms"
    __table_args__ = (UniqueConstraint("school_year", "number"),)
    id: Mapped[str] = pk()
    school_year: Mapped[str] = mapped_column(String(9))  # "2026/27"
    number: Mapped[int]
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class Break(Base):
    __tablename__ = "breaks"
    id: Mapped[str] = pk()
    school_year: Mapped[str] = mapped_column(String(9), index=True)
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class GroupCourse(Base):
    __tablename__ = "group_courses"
    id: Mapped[str] = pk()
    name_cs: Mapped[str] = mapped_column(String(100), unique=True)
    name_en: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))
    duration: Mapped[int]
    capacity: Mapped[int]
    age_min: Mapped[int]
    age_max: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)


class Teacher(Base):
    __tablename__ = "teachers"
    id: Mapped[str] = pk()  # the same id as the account in identity
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50), default="")
    teaches: Mapped[list] = mapped_column(JSON, default=list)  # instruments and group kinds
    active: Mapped[bool] = mapped_column(default=True)


class Availability(Base):
    __tablename__ = "availability"
    id: Mapped[str] = pk()
    teacher_id: Mapped[str] = ref("teachers.id", ondelete="CASCADE")
    building_id: Mapped[str] = ref("buildings.id")
    weekday: Mapped[int]
    start_min: Mapped[int]
    end_min: Mapped[int]


class Family(Base):
    __tablename__ = "families"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(200), unique=True)
    parent_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50), default="")
    language: Mapped[str] = mapped_column(String(2), default="cs")
    address: Mapped[str] = mapped_column(String(300), default="")
    left_on: Mapped[date | None] = mapped_column(Date)
    # An invoice is 30 days overdue: no make-up bookings, no place for a coming term.
    makeup_blocked: Mapped[bool] = mapped_column(default=False)
    children: Mapped[list["Child"]] = relationship(back_populates="family", order_by="Child.birth_date")


class Child(Base):
    __tablename__ = "children"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("families.id", ondelete="CASCADE")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date] = mapped_column(Date)
    photo_consent: Mapped[bool | None]  # None: not answered, treated as no
    family: Mapped[Family] = relationship(back_populates="children")

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[str] = pk()
    family_id: Mapped[str | None] = ref("families.id", ondelete="CASCADE", nullable=True)
    child_id: Mapped[str | None] = ref("children.id", ondelete="CASCADE", nullable=True)
    parent_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200), index=True)
    phone: Mapped[str] = mapped_column(String(50), default="")
    language: Mapped[str] = mapped_column(String(2), default="cs")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date] = mapped_column(Date)
    instrument: Mapped[str | None] = mapped_column(String(20))
    duration: Mapped[int | None]
    group_course_id: Mapped[str | None] = ref("group_courses.id", nullable=True)
    preferred_times: Mapped[str] = mapped_column(Text, default="")
    experience: Mapped[str] = mapped_column(Text, default="")
    # new, trial, waiting, offered, accepted, declined, closed
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    group_course: Mapped[GroupCourse | None] = relationship(lazy="joined")


class Slot(Base):
    """A fixed time in the week of one term: teacher, room, and one student or one group."""
    __tablename__ = "slots"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("terms.id")
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    weekday: Mapped[int]
    start_min: Mapped[int]
    duration: Mapped[int]
    instrument: Mapped[str | None] = mapped_column(String(20))
    group_course_id: Mapped[str | None] = ref("group_courses.id", nullable=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    term: Mapped[Term] = relationship(lazy="joined")
    teacher: Mapped[Teacher] = relationship(lazy="joined")
    room: Mapped[Room] = relationship(lazy="joined")
    group_course: Mapped[GroupCourse | None] = relationship(lazy="joined")
    enrolments: Mapped[list["Enrolment"]] = relationship(back_populates="slot")


class Enrolment(Base):
    __tablename__ = "enrolments"
    id: Mapped[str] = pk()
    child_id: Mapped[str] = ref("children.id", ondelete="CASCADE")
    slot_id: Mapped[str] = ref("slots.id")
    term_id: Mapped[str] = ref("terms.id")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    child: Mapped[Child] = relationship(lazy="joined")
    slot: Mapped[Slot] = relationship(back_populates="enrolments", lazy="joined")
    term: Mapped[Term] = relationship(lazy="joined")


class Offer(Base):
    __tablename__ = "offers"
    id: Mapped[str] = pk()
    application_id: Mapped[str] = ref("applications.id", ondelete="CASCADE")
    term_id: Mapped[str] = ref("terms.id")
    slot_id: Mapped[str | None] = ref("slots.id", nullable=True)  # a group's slot
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    weekday: Mapped[int]
    start_min: Mapped[int]
    duration: Mapped[int]
    start_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    application: Mapped[Application] = relationship(lazy="joined")
    term: Mapped[Term] = relationship(lazy="joined")
    teacher: Mapped[Teacher] = relationship(lazy="joined")
    room: Mapped[Room] = relationship(lazy="joined")


class Continuation(Base):
    """Does a current student go on in the next term?"""
    __tablename__ = "continuations"
    __table_args__ = (UniqueConstraint("enrolment_id", "term_id"),)
    id: Mapped[str] = pk()
    enrolment_id: Mapped[str] = ref("enrolments.id", ondelete="CASCADE")
    term_id: Mapped[str] = ref("terms.id")
    slot_id: Mapped[str | None] = ref("slots.id", nullable=True)  # the group's slot in the new term
    deadline: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    new_enrolment_id: Mapped[str | None] = ref("enrolments.id", ondelete="SET NULL", nullable=True)
    enrolment: Mapped[Enrolment] = relationship(foreign_keys=[enrolment_id], lazy="joined")
    term: Mapped[Term] = relationship(lazy="joined")


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("terms.id")
    slot_id: Mapped[str | None] = ref("slots.id", nullable=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    start_min: Mapped[int]
    duration: Mapped[int]
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    kind: Mapped[str] = mapped_column(String(10))  # regular, makeup, moved, trial
    instrument: Mapped[str | None] = mapped_column(String(20))
    group_course_id: Mapped[str | None] = ref("group_courses.id", nullable=True)
    cancelled_by: Mapped[str | None] = mapped_column(String(10))  # teacher, school
    cancel_reason: Mapped[str] = mapped_column(String(300), default="")
    marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    original_lesson_id: Mapped[str | None] = ref("lessons.id", nullable=True)
    version: Mapped[int] = mapped_column(default=0)
    teacher: Mapped[Teacher] = relationship(lazy="joined")
    room: Mapped[Room] = relationship(lazy="joined")
    group_course: Mapped[GroupCourse | None] = relationship(lazy="joined")
    attendances: Mapped[list["Attendance"]] = relationship(
        back_populates="lesson", lazy="selectin", cascade="all, delete-orphan")


class Attendance(Base):
    __tablename__ = "attendances"
    __table_args__ = (UniqueConstraint("lesson_id", "child_id"),)
    id: Mapped[str] = pk()
    lesson_id: Mapped[str] = ref("lessons.id", ondelete="CASCADE")
    child_id: Mapped[str] = ref("children.id", ondelete="CASCADE")
    enrolment_id: Mapped[str | None] = ref("enrolments.id", ondelete="SET NULL", nullable=True)
    mark: Mapped[str | None] = mapped_column(String(12))  # attended, excused, not_excused
    note: Mapped[str] = mapped_column(Text, default="")
    excused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    excused_in_time: Mapped[bool | None]
    lesson: Mapped[Lesson] = relationship(back_populates="attendances")
    child: Mapped[Child] = relationship(lazy="joined")


class FreeTime(Base):
    """A time a teacher offers for make-up lessons."""
    __tablename__ = "free_times"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("terms.id")
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    date: Mapped[date] = mapped_column(Date, index=True)
    start_min: Mapped[int]
    duration: Mapped[int]
    lesson_id: Mapped[str | None] = ref("lessons.id", ondelete="SET NULL", nullable=True)
    teacher: Mapped[Teacher] = relationship(lazy="joined")
    room: Mapped[Room] = relationship(lazy="joined")


class Concert(Base):
    __tablename__ = "concerts"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String(200))
    date: Mapped[date] = mapped_column(Date, index=True)
    start_min: Mapped[int]
    duration: Mapped[int]
    room_id: Mapped[str] = ref("rooms.id")
    booked: Mapped[bool] = mapped_column(default=False)
    room: Mapped[Room] = relationship(lazy="joined")
    items: Mapped[list["ConcertItem"]] = relationship(
        order_by="ConcertItem.position", cascade="all, delete-orphan")


class ConcertItem(Base):
    __tablename__ = "concert_items"
    id: Mapped[str] = pk()
    concert_id: Mapped[str] = ref("concerts.id", ondelete="CASCADE")
    position: Mapped[int]
    child_id: Mapped[str] = ref("children.id", ondelete="CASCADE")
    teacher_id: Mapped[str] = ref("teachers.id")
    piece: Mapped[str] = mapped_column(String(300))
    child: Mapped[Child] = relationship(lazy="joined")
    teacher: Mapped[Teacher] = relationship(lazy="joined")


class SummerCourse(Base):
    """The summer course's hold on the hall. Bookings and money are billing's."""
    __tablename__ = "summer_courses"
    id: Mapped[str] = pk()
    start_date: Mapped[date] = mapped_column(Date)  # the first of five mornings in a row
    room_id: Mapped[str] = ref("rooms.id")
    cancelled: Mapped[bool] = mapped_column(default=False)
    room: Mapped[Room] = relationship(lazy="joined")


class ClosedMonth(Base):
    """Months that billing has closed for teachers' pay; their lessons never change."""
    __tablename__ = "closed_months"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
