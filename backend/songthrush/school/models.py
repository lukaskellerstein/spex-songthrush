from datetime import date
from datetime import date as Day
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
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
    needs: Mapped[str] = mapped_column(String(10), default="none")  # none, piano, drums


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
    # It left and its courses ended: no sign-in and no messages; see leaving.py.
    stopped: Mapped[bool] = mapped_column(Boolean, default=False)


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


class WeeklyLesson(Base):
    """A fixed time in the week for one term: an individual lesson or a group meeting."""

    __tablename__ = "weekly_lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"))
    term: Mapped[int] = mapped_column(Integer)  # 1 or 2
    weekday: Mapped[int] = mapped_column(Integer)  # 0 is Monday
    start: Mapped[str] = mapped_column(String(5))  # "15:00", Prague time
    end: Mapped[str] = mapped_column(String(5))
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    # Exactly one of the two: the instrument of an individual lesson, or the group course.
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("group_courses.id"))


class Place(Base):
    """A student's place in a weekly lesson: their course."""

    __tablename__ = "places"
    __table_args__ = (UniqueConstraint("weekly_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    weekly_id: Mapped[int] = mapped_column(ForeignKey("weekly_lessons.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    starts_on: Mapped[date] = mapped_column(Date)


class Lesson(Base):
    """One dated lesson."""

    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    weekly_id: Mapped[int] = mapped_column(ForeignKey("weekly_lessons.id"))  # the course
    date: Mapped[Day] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    status: Mapped[str] = mapped_column(String(20))  # planned, cancelled_teacher, cancelled_school
    moved_from: Mapped[Day | None] = mapped_column(Date)  # the first date of a moved lesson
    makeup_for: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))  # a make-up lesson


class LessonStudent(Base):
    """A student in one dated lesson, with their mark and note."""

    __tablename__ = "lesson_students"
    __table_args__ = (UniqueConstraint("lesson_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    mark: Mapped[str | None] = mapped_column(String(20))
    # attended, excused, not_excused, cancelled_teacher
    note: Mapped[str] = mapped_column(Text, default="")
    # Set while the mark comes from the parent's excuse, not from the teacher or office.
    excused_at: Mapped[float | None] = mapped_column(Float(precision=53))


class Application(Base):
    """A wish to join a course. While waiting or offered it can have a trial lesson; while
    offered it holds a weekly time (the offer_ columns)."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    # Exactly one of the two, as in a weekly lesson.
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("group_courses.id"))
    days: Mapped[list[int]] = mapped_column(JSON)  # weekdays that suit, 0 is Monday
    times: Mapped[str] = mapped_column(Text)
    plays: Mapped[str] = mapped_column(Text)  # what the child already plays
    created_at: Mapped[float] = mapped_column(Float(precision=53))  # the order of the list
    status: Mapped[str] = mapped_column(String(20))  # waiting, offered, accepted, declined
    # The trial_ columns are all set or all empty, and so are the offer_ columns. They are
    # typed as set: read them only after the status or trial_date says that they are.
    trial_date: Mapped[date] = mapped_column(Date, nullable=True)
    trial_start: Mapped[str] = mapped_column(String(5), nullable=True)
    trial_end: Mapped[str] = mapped_column(String(5), nullable=True)
    trial_teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"), nullable=True)
    trial_room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    offer_year: Mapped[int] = mapped_column(ForeignKey("school_years.year"), nullable=True)
    offer_term: Mapped[int] = mapped_column(Integer, nullable=True)
    offer_weekday: Mapped[int] = mapped_column(Integer, nullable=True)
    offer_start: Mapped[str] = mapped_column(String(5), nullable=True)
    offer_end: Mapped[str] = mapped_column(String(5), nullable=True)
    offer_teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"), nullable=True)
    offer_room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    offer_starts_on: Mapped[date] = mapped_column(Date, nullable=True)


class FreedPlace(Base):
    """A weekly time of a course that became free, until it is offered or dismissed."""

    __tablename__ = "freed_places"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("group_courses.id"))
    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"))
    term: Mapped[int] = mapped_column(Integer)
    weekday: Mapped[int] = mapped_column(Integer)
    start: Mapped[str] = mapped_column(String(5))
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))


class FreeTime(Base):
    """A time that a teacher offers for a make-up lesson, with its room, until it is booked."""

    __tablename__ = "free_times"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"))
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))
    date: Mapped[Day] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))


class MoneyBack(Base):
    """A cancelled lesson that was not made up by the end of its term."""

    __tablename__ = "money_back"
    __table_args__ = (UniqueConstraint("lesson_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    recorded_at: Mapped[float] = mapped_column(Float(precision=53))


class ConfirmationRound(Base):
    """The office asks current students to confirm their places in this term."""

    __tablename__ = "confirmation_rounds"
    __table_args__ = (UniqueConstraint("year", "term"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"))
    term: Mapped[int] = mapped_column(Integer)
    last_date: Mapped[date] = mapped_column(Date)  # confirming is possible to its end
    released: Mapped[bool] = mapped_column(Boolean)  # the unconfirmed places are recorded free


class ConfirmationAnswer(Base):
    """A parent confirmed or declined one place of the term before."""

    __tablename__ = "confirmation_answers"
    __table_args__ = (UniqueConstraint("round_id", "weekly_id", "student_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("confirmation_rounds.id"))
    weekly_id: Mapped[int] = mapped_column(Integer)  # of the term before; it may go later
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    confirmed: Mapped[bool] = mapped_column(Boolean)


class InvoiceRun(Base):
    """A term whose invoices the office has sent."""

    __tablename__ = "invoice_runs"

    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"), primary_key=True)
    term: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    sent_on: Mapped[date] = mapped_column(Date)


class BillingTold(Base):
    """What billing was last told about a family."""

    __tablename__ = "billing_told"

    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), primary_key=True, autoincrement=False
    )
    facts: Mapped[dict[str, Any]] = mapped_column(JSON)


class Debt(Base):
    """The oldest due date of a family's unpaid invoices, as billing last told it."""

    __tablename__ = "debts"

    family_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    oldest_due: Mapped[date] = mapped_column(Date)


class RentalInstrument(Base):
    """One instrument that the school owns and rents, with its own number."""

    __tablename__ = "rental_instruments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[str] = mapped_column(String(40), unique=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))  # the kind
    size: Mapped[str] = mapped_column(String(10))  # of a violin; empty for the others
    condition: Mapped[str] = mapped_column(String(10))  # good, damaged, in_repair


class Rental(Base):
    """From a term until the instrument is returned."""

    __tablename__ = "rentals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rental_instrument_id: Mapped[int] = mapped_column(ForeignKey("rental_instruments.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    year: Mapped[int] = mapped_column(ForeignKey("school_years.year"))  # the first term
    term: Mapped[int] = mapped_column(Integer)
    rented_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)
    returned_condition: Mapped[str | None] = mapped_column(String(10))
    keep: Mapped[int | None] = mapped_column(Integer)  # of the deposit, in CZK
    reason: Mapped[str] = mapped_column(String(500))


class Concert(Base):
    """A student concert. It books its hall and the program's teachers and students."""

    __tablename__ = "concerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[Day] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))  # the hall


class ConcertItem(Base):
    """One piece of a concert's program."""

    __tablename__ = "concert_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    concert_id: Mapped[int] = mapped_column(ForeignKey("concerts.id"))
    position: Mapped[int] = mapped_column(Integer)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    piece: Mapped[str] = mapped_column(String(200))
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))


class ClosedMonth(Base):
    """A month whose lessons were counted for teachers' pay. Its lessons stay as they are."""

    __tablename__ = "closed_months"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    month: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)


class PastTrial(Base):
    """A trial lesson that took place before a later one replaced it on the application."""

    __tablename__ = "past_trials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("staff.id"))
    date: Mapped[Day] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
