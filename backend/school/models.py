from datetime import date, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.web import new_id

Day = date  # for a column that is itself called date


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


class Slot(Base):
    """A weekly lesson time in one term. A group has several places on one slot."""

    __tablename__ = "slots"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("terms.id")
    course_id: Mapped[str] = ref("courses.id")
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    weekday: Mapped[int]
    start: Mapped[int]
    minutes: Mapped[int]
    first_date: Mapped[date]  # no lessons before this day


class Place(Base):
    """A student on a slot. held: reserved, not yet accepted or confirmed."""

    __tablename__ = "places"
    id: Mapped[str] = pk()
    slot_id: Mapped[str] = ref("slots.id")
    student_id: Mapped[str] = ref("students.id")
    start_date: Mapped[date]
    end_date: Mapped[date | None]  # the first day without lessons
    status: Mapped[str] = mapped_column(String(10), default="active")  # held | active | ended


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[str] = pk()
    slot_id: Mapped[str | None] = mapped_column(
        ForeignKey("slots.id", ondelete="SET NULL"), index=True
    )
    term_id: Mapped[str] = ref("terms.id")
    course_id: Mapped[str] = ref("courses.id")
    teacher_id: Mapped[str] = ref("teachers.id")
    room_id: Mapped[str] = ref("rooms.id")
    date: Mapped[Day] = mapped_column(index=True)
    start: Mapped[int]
    minutes: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10), default="regular")  # regular|makeup|trial
    # planned | cancelled_teacher | cancelled_school
    status: Mapped[str] = mapped_column(String(20), default="planned")
    moved_from_id: Mapped[str | None] = mapped_column(String(36))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LessonStudent(Base):
    __tablename__ = "lesson_students"
    __table_args__ = (UniqueConstraint("lesson_id", "student_id"),)
    id: Mapped[str] = pk()
    lesson_id: Mapped[str] = ref("lessons.id")
    student_id: Mapped[str] = ref("students.id")
    place_id: Mapped[str | None] = mapped_column(String(36), index=True)
    mark: Mapped[str | None] = mapped_column(String(12))  # attended|excused|not_excused
    note: Mapped[str] = mapped_column(Text, default="")
    excused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Application(Base):
    """A wish for a place. While it is "waiting" it is on the waiting list of its course."""

    __tablename__ = "applications"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("families.id")
    student_id: Mapped[str] = ref("students.id")
    course_id: Mapped[str] = ref("courses.id")
    minutes: Mapped[int | None]
    preferred: Mapped[str] = mapped_column(Text, default="")
    plays: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="waiting")
    # waiting | offered | accepted | declined | withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    privacy_ack_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    trial_lesson_id: Mapped[str | None] = mapped_column(String(36))
    place_id: Mapped[str | None] = mapped_column(String(36))


class FreedPlace(Base):
    """A place that became free while someone waits: the office should look."""

    __tablename__ = "freed_places"
    id: Mapped[str] = pk()
    course_id: Mapped[str] = ref("courses.id")
    slot_id: Mapped[str | None] = mapped_column(String(36))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    done: Mapped[bool] = mapped_column(default=False)


class Round(Base):
    """Confirmation that students go on in the next term, until the deadline."""

    __tablename__ = "rounds"
    id: Mapped[str] = pk()
    from_term_id: Mapped[str] = ref("terms.id")
    term_id: Mapped[str] = ref("terms.id")
    deadline: Mapped[date]  # the last day to answer


class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = pk()
    round_id: Mapped[str] = ref("rounds.id")
    old_place_id: Mapped[str] = mapped_column(String(36))
    new_place_id: Mapped[str | None] = mapped_column(String(36))
    student_id: Mapped[str] = ref("students.id")
    course_id: Mapped[str] = ref("courses.id")
    # waiting | yes | no | expired | conflict (the old time cannot be kept)
    answer: Mapped[str] = mapped_column(String(10), default="waiting")


class ClosedMonth(Base):
    """A month that billing closed for teachers' pay: its lessons no longer change."""

    __tablename__ = "closed_months"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM


class Right(Base):
    """A right to one make-up lesson, born from one missed individual lesson."""

    __tablename__ = "makeup_rights"
    __table_args__ = (UniqueConstraint("origin_lesson_id", "student_id"),)
    id: Mapped[str] = pk()
    student_id: Mapped[str] = ref("students.id")
    teacher_id: Mapped[str] = mapped_column(String(36))
    course_id: Mapped[str] = ref("courses.id")
    term_id: Mapped[str] = ref("terms.id")
    minutes: Mapped[int]
    origin_lesson_id: Mapped[str] = mapped_column(String(36))
    place_id: Mapped[str] = mapped_column(String(36))
    reason: Mapped[str] = mapped_column(String(10))  # teacher | school | excused
    # open | booked | used | ended | paid (money back recorded)
    status: Mapped[str] = mapped_column(String(10), default="open")
    # One make-up time holds one booking.
    makeup_lesson_id: Mapped[str | None] = mapped_column(String(36), unique=True)


class MoneyBack(Base):
    """A lesson the family gets money back for. Billing works out the amount."""

    __tablename__ = "money_back"
    __table_args__ = (UniqueConstraint("lesson_id", "student_id"),)
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("families.id")
    student_id: Mapped[str] = ref("students.id")
    place_id: Mapped[str] = mapped_column(String(36))
    lesson_id: Mapped[str] = mapped_column(String(36))
    term_id: Mapped[str] = mapped_column(String(36))
    recorded_on: Mapped[date]


class Concert(Base):
    __tablename__ = "concerts"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String(100))
    date: Mapped[Day]
    start: Mapped[int]
    minutes: Mapped[int]
    room_id: Mapped[str] = ref("rooms.id")
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | confirmed


class ConcertItem(Base):
    """One piece of the program."""

    __tablename__ = "concert_items"
    id: Mapped[str] = pk()
    concert_id: Mapped[str] = ref("concerts.id")
    position: Mapped[int]
    student_id: Mapped[str] = ref("students.id")
    teacher_id: Mapped[str] = ref("teachers.id")
    piece: Mapped[str] = mapped_column(String(200))


class SummerCourse(Base):
    """Five mornings in July. The times, places and ages are the same every year."""

    __tablename__ = "summer_courses"
    id: Mapped[str] = pk()
    start: Mapped[date]  # a Monday
    room_id: Mapped[str] = ref("rooms.id")
    price: Mapped[int | None]  # whole CZK for one child, set by the director
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | cancelled
    checked: Mapped[bool] = mapped_column(default=False)  # enough children a week before


class SummerBooking(Base):
    """One child on one summer course, with what the parent typed."""

    __tablename__ = "summer_bookings"
    id: Mapped[str] = pk()
    course_id: Mapped[str] = ref("summer_courses.id")
    # Set once it is paid.
    family_id: Mapped[str | None] = mapped_column(String(36), index=True)
    student_id: Mapped[str | None] = mapped_column(String(36))
    made_family: Mapped[bool] = mapped_column(default=False)
    parent_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(30))
    language: Mapped[str] = mapped_column(String(2))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date]
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))  # held | paid | failed | cancelled
    held_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    privacy_ack_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_on: Mapped[date | None]
