import datetime as dt
import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def pk():
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


def ref(target, **kw):
    return mapped_column(ForeignKey(target), index=True, **kw)


class Building(Base):
    __tablename__ = "building"
    id: Mapped[str] = pk()
    name: Mapped[str]


class OpeningHours(Base):
    __tablename__ = "opening_hours"
    __table_args__ = (UniqueConstraint("building_id", "weekday"),)
    id: Mapped[str] = pk()
    building_id: Mapped[str] = ref("building.id")
    weekday: Mapped[int]  # 0 = Monday
    opens: Mapped[dt.time]
    closes: Mapped[dt.time]


class Room(Base):
    __tablename__ = "room"
    id: Mapped[str] = pk()
    building_id: Mapped[str] = ref("building.id")
    name: Mapped[str]
    capacity: Mapped[int]
    has_piano: Mapped[bool] = mapped_column(default=False)
    grand_piano: Mapped[bool] = mapped_column(default=False)
    drum_room: Mapped[bool] = mapped_column(default=False)
    is_hall: Mapped[bool] = mapped_column(default=False)


class SchoolYear(Base):
    __tablename__ = "school_year"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(unique=True)


class Term(Base):
    __tablename__ = "term"
    __table_args__ = (UniqueConstraint("year_id", "number"),)
    id: Mapped[str] = pk()
    year_id: Mapped[str] = ref("school_year.id")
    number: Mapped[int]
    starts: Mapped[dt.date]
    ends: Mapped[dt.date]


class DayOff(Base):
    __tablename__ = "day_off"
    id: Mapped[str] = pk()
    year_id: Mapped[str] = ref("school_year.id")
    starts: Mapped[dt.date]
    ends: Mapped[dt.date]
    name: Mapped[str]
    holiday: Mapped[bool] = mapped_column(default=False)


class Course(Base):
    __tablename__ = "course"
    id: Mapped[str] = pk()
    kind: Mapped[str] = mapped_column(String(10))  # individual | group
    instrument: Mapped[str | None] = mapped_column(String(20))
    name_cs: Mapped[str]
    name_en: Mapped[str]
    duration: Mapped[int | None]  # group only; individual length is chosen at placement
    capacity: Mapped[int] = mapped_column(default=1)
    age_min: Mapped[int | None]
    age_max: Mapped[int | None]
    price_code: Mapped[str | None] = mapped_column(String(30))  # group only
    active: Mapped[bool] = mapped_column(default=True)


class Teacher(Base):
    __tablename__ = "teacher"
    id: Mapped[str] = pk()  # the account id from identity
    name: Mapped[str]
    email: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)


class Availability(Base):
    __tablename__ = "availability"
    id: Mapped[str] = pk()
    teacher_id: Mapped[str] = ref("teacher.id")
    building_id: Mapped[str] = ref("building.id")
    weekday: Mapped[int]
    starts: Mapped[dt.time]
    ends: Mapped[dt.time]


class Family(Base):
    __tablename__ = "family"
    id: Mapped[str] = pk()
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    phone: Mapped[str] = mapped_column(default="")
    language: Mapped[str] = mapped_column(String(2), default="cs")
    left_on: Mapped[dt.date | None]
    blocked: Mapped[bool] = mapped_column(default=False)  # unpaid invoice 30 days past due


class Student(Base):
    __tablename__ = "student"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = ref("family.id")
    name: Mapped[str]
    birth_date: Mapped[dt.date]
    photo_consent: Mapped[bool | None]  # None = not answered, treated as no


class Application(Base):
    __tablename__ = "application"
    id: Mapped[str] = pk()
    student_id: Mapped[str] = ref("student.id")
    course_id: Mapped[str] = ref("course.id")
    duration: Mapped[int | None]
    preferred: Mapped[str] = mapped_column(default="")
    experience: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(10), default="new")
    created_at: Mapped[dt.datetime]
    enrolment_id: Mapped[str | None] = mapped_column(String(36))

    @property
    def family_id(self) -> str:
        from sqlalchemy.orm import object_session

        return object_session(self).get(Student, self.student_id).family_id


class Slot(Base):
    """A fixed weekly time in one term."""
    __tablename__ = "slot"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("term.id")
    course_id: Mapped[str] = ref("course.id")
    teacher_id: Mapped[str] = ref("teacher.id")
    room_id: Mapped[str] = ref("room.id")
    weekday: Mapped[int]
    start: Mapped[dt.time]
    duration: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    origin_id: Mapped[str | None] = mapped_column(String(36))  # slot of the previous term


class Enrolment(Base):
    __tablename__ = "enrolment"
    id: Mapped[str] = pk()
    student_id: Mapped[str] = ref("student.id")
    slot_id: Mapped[str] = ref("slot.id")
    term_id: Mapped[str] = ref("term.id")
    status: Mapped[str] = mapped_column(String(10))  # offered awaiting active declined lapsed ended
    starts: Mapped[dt.date]
    ends: Mapped[dt.date | None]
    price_code: Mapped[str] = mapped_column(String(30))
    total_lessons: Mapped[int]
    billable_lessons: Mapped[int]
    confirm_by: Mapped[dt.date | None]
    previous_id: Mapped[str | None] = mapped_column(String(36))


class Lesson(Base):
    __tablename__ = "lesson"
    id: Mapped[str] = pk()
    term_id: Mapped[str] = ref("term.id")
    slot_id: Mapped[str | None] = ref("slot.id", nullable=True)
    course_id: Mapped[str] = ref("course.id")
    kind: Mapped[str] = mapped_column(String(8))  # regular | makeup | trial
    date: Mapped[dt.date] = mapped_column(index=True)
    start: Mapped[dt.time]
    duration: Mapped[int]
    room_id: Mapped[str] = ref("room.id")
    teacher_id: Mapped[str] = ref("teacher.id")
    state: Mapped[str] = mapped_column(String(10), default="scheduled")  # scheduled cancelled removed
    cancelled_by: Mapped[str | None] = mapped_column(String(8))  # teacher school family


class Participant(Base):
    __tablename__ = "participant"
    __table_args__ = (UniqueConstraint("lesson_id", "student_id"),)
    id: Mapped[str] = pk()
    lesson_id: Mapped[str] = ref("lesson.id")
    student_id: Mapped[str] = ref("student.id")
    enrolment_id: Mapped[str | None] = ref("enrolment.id", nullable=True)  # None for a trial
    mark: Mapped[str | None] = mapped_column(String(18))
    note: Mapped[str] = mapped_column(default="")
    refunded: Mapped[bool] = mapped_column(default=False)
    makes_up: Mapped[str | None] = mapped_column(String(36), index=True)  # the missed participant


class FreeTime(Base):
    __tablename__ = "free_time"
    id: Mapped[str] = pk()
    teacher_id: Mapped[str] = ref("teacher.id")
    room_id: Mapped[str] = ref("room.id")
    date: Mapped[dt.date]
    start: Mapped[dt.time]
    duration: Mapped[int]
    lesson_id: Mapped[str | None] = ref("lesson.id", nullable=True)


class ClosedMonth(Base):
    __tablename__ = "closed_month"
    year: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(primary_key=True)


class Concert(Base):
    __tablename__ = "concert"
    id: Mapped[str] = pk()
    title: Mapped[str]
    date: Mapped[dt.date]
    start: Mapped[dt.time]
    end: Mapped[dt.time]
    room_id: Mapped[str] = ref("room.id")


class ProgramItem(Base):
    __tablename__ = "program_item"
    id: Mapped[str] = pk()
    concert_id: Mapped[str] = ref("concert.id")
    student_id: Mapped[str] = ref("student.id")
    teacher_id: Mapped[str] = ref("teacher.id")
    piece: Mapped[str]


class SummerCourse(Base):
    """Five mornings in the hall, outside the terms."""
    __tablename__ = "summer_course"
    id: Mapped[str] = pk()
    first_day: Mapped[dt.date]
    room_id: Mapped[str] = ref("room.id")
    price: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))  # open going cancelled


class SummerBooking(Base):
    __tablename__ = "summer_booking"
    id: Mapped[str] = pk()
    course_id: Mapped[str] = ref("summer_course.id")
    student_id: Mapped[str] = ref("student.id")
    status: Mapped[str] = mapped_column(String(10))  # paying booked returned
    created_at: Mapped[dt.datetime]
    held_until: Mapped[dt.datetime]
