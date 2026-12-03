"""Make-up lessons: teachers offer free times, parents book them for missed individual
lessons, and what the school could not make up by the end of a term is recorded for money
back.

A right to a make-up is not stored: it follows from the marks. A missed lesson is made up
once a make-up lesson for it stands (one that the teacher or school did not cancel).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date as Day
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.common.db import get_db
from songthrush.common.fields import MESSAGE_REQUESTED, Clock
from songthrush.school import planning
from songthrush.school.models import (
    Building,
    Debt,
    Family,
    FreeTime,
    Instrument,
    Lesson,
    LessonStudent,
    MoneyBack,
    Place,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)
from songthrush.school.timetable import where

BOOKING_SECONDS = 24 * 3600  # a make-up is booked at least this long before it begins
CANCELLED = "cancelled_teacher"
BLOCK_AFTER = timedelta(days=30)  # after the due date of an unpaid invoice

router = APIRouter(prefix="/api/school")
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my")


@dataclass
class Missed:
    """A student's individual lesson, with their mark in it."""

    lesson: Lesson
    row: LessonStudent
    weekly: WeeklyLesson

    @property
    def cancelled(self) -> bool:
        """Cancelled by the teacher or the school."""
        return self.lesson.status == "cancelled_school" or self.row.mark == CANCELLED


def _individual(db: Session, *conditions) -> list[Missed]:
    """Individual lessons that are not make-up lessons themselves, the oldest first."""
    query = (
        select(Lesson, LessonStudent, WeeklyLesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(WeeklyLesson.instrument_id.is_not(None), Lesson.makeup_for.is_(None), *conditions)
        .order_by(Lesson.date, Lesson.start, Lesson.id)
    )
    return [Missed(*row) for row in db.execute(query).all()]


def _made_up(db: Session) -> set[tuple[int, int]]:
    """(missed lesson, student) for every make-up lesson that stands. One that the family
    missed or excused stands too: it uses up the right."""
    query = (
        select(Lesson.makeup_for, LessonStudent.student_id)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(Lesson.makeup_for.is_not(None), Lesson.status == "planned")
    )
    return {(int(lesson_id or 0), student_id) for lesson_id, student_id in db.execute(query)}


def _course(missed: Missed) -> tuple[int | None, int, int]:
    """A course in a term: the instrument, whichever weekly time it has."""
    return missed.weekly.instrument_id, missed.weekly.year, missed.weekly.term


def rights(db: Session, student_id: int) -> list[Missed]:
    """The missed lessons that the student can still book a make-up for."""
    lessons = _individual(db, LessonStudent.student_id == student_id)
    made = _made_up(db)
    # The courses and terms whose one make-up for an excused lesson is taken.
    taken = {_course(m) for m in lessons if not m.cancelled and (m.lesson.id, student_id) in made}
    found = []
    for missed in lessons:
        if missed.cancelled:
            if (missed.lesson.id, student_id) not in made:
                found.append(missed)
        elif missed.row.mark == "excused" and _course(missed) not in taken:
            taken.add(_course(missed))
            found.append(missed)
    return found


def settle(db: Session) -> None:
    """Record for money back every lesson that the teacher or school cancelled, in a term
    that is over, with no make-up that stands. Safe to run again."""
    years = {y.year: y for y in db.scalars(select(SchoolYear))}
    today = planning.today()
    cancelled = _individual(
        db, or_(Lesson.status == "cancelled_school", LessonStudent.mark == CANCELLED)
    )
    due = {
        (m.lesson.id, m.row.student_id)
        for m in cancelled
        if planning.term_span(years[m.weekly.year], m.weekly.term)[1] < today
    } - _made_up(db)
    recorded = {(r.lesson_id, r.student_id): r for r in db.scalars(select(MoneyBack))}
    for lesson_id, student_id in sorted(due - recorded.keys()):
        db.add(MoneyBack(lesson_id=lesson_id, student_id=student_id, recorded_at=clock.now()))
    for key in recorded.keys() - due:  # a mark was corrected afterwards
        db.delete(recorded[key])


class MoneyBackView(BaseModel):
    lesson_id: int
    student_id: int
    student: str
    family_id: int
    course: str
    year: int
    term: int
    date: Day
    minutes: int


@office.get("/money-back")
def money_back(db: Session = Depends(get_db)) -> list[MoneyBackView]:
    query = (
        select(MoneyBack, Lesson, WeeklyLesson, Student)
        .join(Lesson, Lesson.id == MoneyBack.lesson_id)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .join(Student, Student.id == MoneyBack.student_id)
        .order_by(Lesson.date, Lesson.start, Lesson.id)
    )
    return [
        MoneyBackView(
            lesson_id=lesson.id,
            student_id=student.id,
            student=student.name,
            family_id=student.family_id,
            course=where(db, weekly, lesson.room_id)["course"],
            year=weekly.year,
            term=weekly.term,
            date=lesson.date,
            minutes=planning.minutes(lesson.end) - planning.minutes(lesson.start),
        )
        for _, lesson, weekly, student in db.execute(query).all()
    ]


class NewFreeTime(BaseModel):
    date: Day
    start: Clock
    length_minutes: int
    room_id: int


class TimeView(BaseModel):
    id: int
    date: Day
    start: str
    end: str
    building: str
    room: str


class BookedView(TimeView):
    course: str
    student: str


class RoomChoice(BaseModel):
    id: int
    building: str
    room: str


class TeacherTimes(BaseModel):
    free: list[TimeView]  # offered and not booked
    booked: list[BookedView]  # the coming make-up lessons
    rooms: list[RoomChoice]
    lengths: list[int]


def _place(db: Session, room_id: int) -> dict[str, str]:
    room = db.get(Room, room_id)
    assert room is not None
    building = db.get(Building, room.building_id)
    assert building is not None
    return {"building": building.name, "room": room.name}


def _time(db: Session, row: FreeTime | Lesson) -> TimeView:
    return TimeView(
        id=row.id,
        date=row.date,
        start=row.start,
        end=row.end,
        **_place(db, row.room_id),
    )


def _coming(rows: Iterable[FreeTime]) -> list[FreeTime]:
    return [row for row in rows if planning.moment(row.date, row.start) > clock.now()]


@mine.get("/free-times")
def my_free_times(
    principal: auth.Principal = Depends(auth.require("teacher")), db: Session = Depends(get_db)
) -> TeacherTimes:
    free = db.scalars(
        select(FreeTime)
        .where(FreeTime.teacher_id == principal.id)
        .order_by(FreeTime.date, FreeTime.start)
    )
    booked = db.execute(
        select(Lesson, WeeklyLesson, Student)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Student, Student.id == LessonStudent.student_id)
        .where(
            Lesson.teacher_id == principal.id,
            Lesson.makeup_for.is_not(None),
            Lesson.status == "planned",
            Lesson.date >= planning.today(),
        )
        .order_by(Lesson.date, Lesson.start)
    ).all()
    rooms = db.execute(
        select(Room, Building)
        .join(Building, Building.id == Room.building_id)
        .order_by(Building.name, Room.name)
    ).all()
    return TeacherTimes(
        free=[_time(db, row) for row in _coming(free)],
        booked=[
            BookedView(
                **_time(db, lesson).model_dump(),
                course=where(db, weekly, lesson.room_id)["course"],
                student=student.name,
            )
            for lesson, weekly, student in booked
        ],
        rooms=[RoomChoice(id=r.id, building=b.name, room=r.name) for r, b in rooms],
        lengths=list(planning.LENGTHS),
    )


@mine.post("/free-times", status_code=201)
def offer_time(
    body: NewFreeTime,
    principal: auth.Principal = Depends(auth.require("teacher")),
    db: Session = Depends(get_db),
) -> TimeView:
    year = db.scalar(
        select(SchoolYear).where(
            SchoolYear.term1_start <= body.date, SchoolYear.term2_end >= body.date
        )
    )
    if year is None:
        raise HTTPException(422, "no_teaching")
    planning.lock_year(db, year.year)
    if planning.moment(body.date, body.start) <= clock.now():
        raise HTTPException(422, "past")
    end = planning.check_free_time(
        db, year, principal.id, body.date, body.start, body.length_minutes, body.room_id
    )
    row = FreeTime(
        year=year.year,
        teacher_id=principal.id,
        date=body.date,
        start=body.start,
        end=end,
        room_id=body.room_id,
    )
    db.add(row)
    db.commit()
    return _time(db, row)


@mine.delete("/free-times/{time_id}", status_code=204)
def withdraw_time(
    time_id: int,
    principal: auth.Principal = Depends(auth.require("teacher")),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(FreeTime, time_id)
    if row is None or row.teacher_id != principal.id:
        raise HTTPException(404, "not_found")
    planning.lock_year(db, row.year)
    db.delete(row)
    db.commit()


class OfferedTime(TimeView):
    teacher: str


class Right(BaseModel):
    lesson_id: int  # the missed lesson
    date: Day
    course: str
    reason: Literal["cancelled", "excused"]
    times: list[OfferedTime]


class ChildRights(BaseModel):
    student_id: int
    name: str
    rights: list[Right]


class Booking(BaseModel):
    student_id: int
    lesson_id: int
    free_time_id: int


class Booked(BaseModel):
    id: int
    date: Day
    start: str
    end: str


def _own_teachers(db: Session, student_id: int, weekly: WeeklyLesson) -> set[str]:
    """Who teaches the student this course in this term now; with no place left, who
    taught the missed lesson's weekly time."""
    query = (
        select(WeeklyLesson.teacher_id)
        .join(Place, Place.weekly_id == WeeklyLesson.id)
        .where(
            Place.student_id == student_id,
            WeeklyLesson.instrument_id == weekly.instrument_id,
            WeeklyLesson.year == weekly.year,
            WeeklyLesson.term == weekly.term,
        )
    )
    return set(db.scalars(query)) or {weekly.teacher_id}


def _term_of(db: Session, weekly: WeeklyLesson) -> tuple[Day, Day]:
    year = db.get(SchoolYear, weekly.year)
    assert year is not None
    return planning.term_span(year, weekly.term)


def _why_not(db: Session, missed: Missed, time: FreeTime) -> str | None:
    """Why this free time cannot make up this lesson."""
    first, last = _term_of(db, missed.weekly)
    instrument = db.get(Instrument, missed.weekly.instrument_id)
    room = db.get(Room, time.room_id)
    assert instrument is not None and room is not None
    length = planning.minutes(missed.lesson.end) - planning.minutes(missed.lesson.start)
    if time.teacher_id not in _own_teachers(db, missed.row.student_id, missed.weekly):
        return "not_your_teacher"
    if not first <= time.date <= last:
        return "other_term"
    if planning.moment(time.date, time.start) - clock.now() < BOOKING_SECONDS:
        return "too_late"
    if planning.minutes(time.end) - planning.minutes(time.start) != length:
        return "wrong_length"
    return planning.room_lacks(instrument, room)


def _children(db: Session, account_id: str) -> list[Student]:
    query = (
        select(Student)
        .join(Family, Family.id == Student.family_id)
        .where(Family.account_id == account_id)
        .order_by(Student.id)
    )
    return list(db.scalars(query))


@mine.get("/makeups")
def my_rights(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[ChildRights]:
    """Each child's rights in terms that are not over, with the times that can be booked."""
    free = list(db.scalars(select(FreeTime).order_by(FreeTime.date, FreeTime.start)))
    children = []
    for student in _children(db, principal.id):
        found = []
        for missed in rights(db, student.id):
            if _term_of(db, missed.weekly)[1] < planning.today():
                continue
            times = []
            for time in free:
                if _why_not(db, missed, time) is None:
                    teacher = db.get(Staff, time.teacher_id)
                    assert teacher is not None
                    times.append(OfferedTime(**_time(db, time).model_dump(), teacher=teacher.name))
            found.append(
                Right(
                    lesson_id=missed.lesson.id,
                    date=missed.lesson.date,
                    course=where(db, missed.weekly, missed.lesson.room_id)["course"],
                    reason="cancelled" if missed.cancelled else "excused",
                    times=times,
                )
            )
        children.append(ChildRights(student_id=student.id, name=student.name, rights=found))
    return children


def on_debt(db: Session, event_id: str, data: dict[str, Any]) -> None:
    """Billing's news of what a family has not paid."""
    row = db.get(Debt, data["family_id"])
    if data["oldest_due"] is None:
        if row:
            db.delete(row)
        return
    db.merge(Debt(family_id=data["family_id"], oldest_due=Day.fromisoformat(data["oldest_due"])))


@mine.post("/makeups", status_code=201)
def book(
    body: Booking,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Booked:
    student = next((s for s in _children(db, principal.id) if s.id == body.student_id), None)
    lesson = db.get(Lesson, body.lesson_id)
    if student is None or lesson is None:
        raise HTTPException(404, "not_found")
    debt = db.get(Debt, student.family_id)
    if debt and planning.today() >= debt.oldest_due + BLOCK_AFTER:
        raise HTTPException(409, "unpaid_invoice")
    weekly = db.get(WeeklyLesson, lesson.weekly_id)
    assert weekly is not None
    year = planning.lock_year(db, weekly.year)
    assert year is not None
    # Read only after the lock: another booking may have just taken the time or the right.
    db.expire_all()
    missed = next((m for m in rights(db, student.id) if m.lesson.id == lesson.id), None)
    if missed is None:
        raise HTTPException(409, "no_right")
    time = db.get(FreeTime, body.free_time_id)
    if time is None:
        raise HTTPException(409, "time_taken")
    refused = _why_not(db, missed, time)
    if refused:
        raise HTTPException(422, refused)

    makeup = Lesson(
        weekly_id=weekly.id,
        date=time.date,
        start=time.start,
        end=time.end,
        teacher_id=time.teacher_id,
        room_id=time.room_id,
        status="planned",
        makeup_for=lesson.id,
    )
    db.delete(time)
    db.flush()
    planning.check_booking(db, year, makeup, student.id)
    db.add(makeup)
    db.flush()
    db.add(LessonStudent(lesson_id=makeup.id, student_id=student.id, note=""))

    family = db.get(Family, student.family_id)
    teacher = db.get(Staff, makeup.teacher_id)
    assert family is not None and teacher is not None
    place = _place(db, makeup.room_id)
    data = {
        "student": student.name,
        "date": makeup.date.isoformat(),
        "time": makeup.start,
        "place": f"{place['building']}, {place['room']}",
        "teacher": teacher.name,
    }
    message = {"kind": "makeup_booked", "account_id": family.account_id, "data": data}
    events.publish(db, MESSAGE_REQUESTED, message)
    db.commit()
    return Booked(id=makeup.id, date=makeup.date, start=makeup.start, end=makeup.end)


router.include_router(office)
router.include_router(mine)
