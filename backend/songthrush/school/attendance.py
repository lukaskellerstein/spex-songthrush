"""What happened in each lesson: teachers mark, parents excuse, the office cancels a
teacher's days and moves cancelled group lessons."""

from datetime import date
from datetime import date as Day
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.common.db import get_db
from songthrush.common.fields import MESSAGE_REQUESTED, Clock
from songthrush.school import months, planning
from songthrush.school.models import (
    Family,
    Lesson,
    LessonStudent,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)
from songthrush.school.timetable import Where, where

EXCUSE_SECONDS = 24 * 3600  # an excuse this long before the lesson counts
CANCELLED = "cancelled_teacher"

router = APIRouter(prefix="/api/school")
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my/lessons")

Mark = Literal["attended", "excused", "not_excused", "cancelled_teacher"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class StudentMark(BaseModel):
    student_id: int
    mark: Mark
    note: Note = ""


class Marks(BaseModel):
    students: list[StudentMark]  # students who are not listed stay as they are


class MarkedStudent(BaseModel):
    student_id: int
    name: str
    mark: str | None
    note: str


class TaughtLesson(Where):
    id: int
    date: Day
    start: str
    end: str
    status: str
    students: list[MarkedStudent]


class Excuse(BaseModel):
    student_id: int


class Excused(BaseModel):
    mark: str


class Days(BaseModel):
    teacher_id: str
    first: date
    last: date

    @model_validator(mode="after")
    def in_order(self) -> "Days":
        if not 0 <= (self.last - self.first).days <= 366:
            raise ValueError("the days are out of order")
        return self


class Cancelled(BaseModel):
    lessons: int


class CancelledLesson(Where):
    id: int
    date: Day
    start: str
    end: str
    teacher: str
    room_id: int
    status: str


class NewTime(BaseModel):
    date: Day
    start: Clock
    room_id: int


def _rows(db: Session, lesson_id: int) -> list[LessonStudent]:
    query = select(LessonStudent).where(LessonStudent.lesson_id == lesson_id)
    return list(db.scalars(query.order_by(LessonStudent.student_id)))


def _weekly(db: Session, lesson: Lesson) -> WeeklyLesson:
    weekly = db.get(WeeklyLesson, lesson.weekly_id)
    assert weekly is not None
    return weekly


def _locked(db: Session, lesson_id: int) -> Lesson:
    """The lesson, with its school year locked against other changes."""
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "not_found")
    planning.lock_year(db, _weekly(db, lesson).year)
    db.refresh(lesson)
    return lesson


def _tell_cancelled(db: Session, lesson: Lesson, student_id: int) -> None:
    """An email to the parent, and a text message too when it is the day of the lesson."""
    student = db.get(Student, student_id)
    assert student is not None
    family = db.get(Family, student.family_id)
    assert family is not None
    data = {
        "student": student.name,
        "course": where(db, _weekly(db, lesson), lesson.room_id)["course"],
        "date": lesson.date.isoformat(),
        "time": lesson.start,
    }
    kinds = ["lesson_cancelled"]
    if lesson.date == planning.today():
        kinds.append("lesson_cancelled_sms")
    for kind in kinds:
        message = {"kind": kind, "account_id": family.account_id, "data": data}
        events.publish(db, MESSAGE_REQUESTED, message)


def _set_mark(db: Session, lesson: Lesson, row: LessonStudent, mark: str) -> None:
    """The teacher's or the office's mark. A new cancellation is told to the parent."""
    if mark == CANCELLED and row.mark != CANCELLED:
        _tell_cancelled(db, lesson, row.student_id)
    row.mark = mark
    row.excused_at = None


def _taught(db: Session, lesson: Lesson) -> TaughtLesson:
    students = []
    for row in _rows(db, lesson.id):
        student = db.get(Student, row.student_id)
        assert student is not None
        students.append(
            MarkedStudent(student_id=student.id, name=student.name, mark=row.mark, note=row.note)
        )
    return TaughtLesson(
        id=lesson.id,
        date=lesson.date,
        start=lesson.start,
        end=lesson.end,
        status=lesson.status,
        students=students,
        **where(db, _weekly(db, lesson), lesson.room_id),
    )


@mine.get("")
def past_lessons(
    principal: auth.Principal = Depends(auth.require("teacher")), db: Session = Depends(get_db)
) -> list[TaughtLesson]:
    """The teacher's lessons that have ended, the newest first."""
    query = (
        select(Lesson)
        .where(Lesson.teacher_id == principal.id, Lesson.date <= planning.today())
        .order_by(Lesson.date.desc(), Lesson.start, Lesson.id)
    )
    taught = [
        _taught(db, lesson)
        for lesson in db.scalars(query)
        if planning.moment(lesson.date, lesson.end) <= clock.now()
    ]
    return [lesson for lesson in taught if lesson.students]


@mine.put("/{lesson_id}")
def mark_lesson(
    lesson_id: int,
    body: Marks,
    principal: auth.Principal = Depends(auth.require("teacher")),
    db: Session = Depends(get_db),
) -> TaughtLesson:
    lesson = _locked(db, lesson_id)
    if lesson.teacher_id != principal.id:
        raise HTTPException(404, "not_found")
    if planning.moment(lesson.date, lesson.end) > clock.now():
        raise HTTPException(422, "not_yet")
    if lesson.status == "cancelled_school":
        raise HTTPException(409, "cancelled_by_school")
    months.refuse_closed(db, lesson.date)
    rows = {row.student_id: row for row in _rows(db, lesson.id)}
    for given in body.students:
        row = rows.get(given.student_id)
        if row is None:
            raise HTTPException(422, "invalid")
        _set_mark(db, lesson, row, given.mark)
        row.note = given.note
    # A lesson is cancelled when it is cancelled for every student in it.
    all_cancelled = bool(rows) and all(row.mark == CANCELLED for row in rows.values())
    lesson.status = CANCELLED if all_cancelled else "planned"
    db.commit()
    return _taught(db, lesson)


@mine.post("/{lesson_id}/excuse")
def excuse(
    lesson_id: int,
    body: Excuse,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Excused:
    lesson = _locked(db, lesson_id)
    row = db.scalar(
        select(LessonStudent)
        .join(Student, Student.id == LessonStudent.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(
            LessonStudent.lesson_id == lesson.id,
            LessonStudent.student_id == body.student_id,
            Family.account_id == principal.id,
        )
    )
    if row is None:
        raise HTTPException(404, "not_found")
    if lesson.status != "planned":
        raise HTTPException(409, "lesson_cancelled")
    if row.mark is not None:
        raise HTTPException(409, "already_marked")
    ahead = planning.moment(lesson.date, lesson.start) - clock.now()
    if ahead <= 0:
        raise HTTPException(422, "past")
    row.mark = "excused" if ahead >= EXCUSE_SECONDS else "not_excused"
    row.excused_at = clock.now()
    db.commit()
    return Excused(mark=row.mark)


@office.post("/cancellations")
def cancel_days(body: Days, db: Session = Depends(get_db)) -> Cancelled:
    """Cancel, as cancelled by the teacher, every lesson of the teacher on these days."""
    teacher = db.get(Staff, body.teacher_id)
    if teacher is None or teacher.role != "teacher":
        raise HTTPException(404, "not_found")
    query = (
        select(Lesson)
        .where(
            Lesson.teacher_id == teacher.id,
            Lesson.date >= body.first,
            Lesson.date <= body.last,
            Lesson.status == "planned",
        )
        .order_by(Lesson.date, Lesson.start, Lesson.id)
    )
    ids = [lesson.id for lesson in db.scalars(query)]
    count = 0
    for lesson_id in ids:
        lesson = _locked(db, lesson_id)
        if lesson.status != "planned":
            continue
        months.refuse_closed(db, lesson.date)
        lesson.status = CANCELLED
        for row in _rows(db, lesson.id):
            _set_mark(db, lesson, row, CANCELLED)
        count += 1
    db.commit()
    return Cancelled(lessons=count)


@office.get("/cancelled-lessons")
def cancelled_group_lessons(db: Session = Depends(get_db)) -> list[CancelledLesson]:
    """The cancelled group lessons of terms that are not over: those that can be moved."""
    today = planning.today()
    years = {y.year: y for y in db.scalars(select(SchoolYear))}
    query = (
        select(Lesson, WeeklyLesson)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(Lesson.status != "planned", WeeklyLesson.group_id.is_not(None))
        .order_by(Lesson.date, Lesson.start, Lesson.id)
    )
    found = []
    for lesson, weekly in db.execute(query).all():
        if planning.term_span(years[weekly.year], weekly.term)[1] < today:
            continue
        teacher = db.get(Staff, lesson.teacher_id)
        assert teacher is not None
        found.append(
            CancelledLesson(
                id=lesson.id,
                date=lesson.date,
                start=lesson.start,
                end=lesson.end,
                teacher=teacher.name,
                room_id=lesson.room_id,
                status=lesson.status,
                **where(db, weekly, lesson.room_id),
            )
        )
    return found


@office.post("/lessons/{lesson_id}/move", status_code=200)
def move(lesson_id: int, body: NewTime, db: Session = Depends(get_db)) -> TaughtLesson:
    """Give a cancelled group lesson another date. It is planned again, with no marks."""
    lesson = _locked(db, lesson_id)
    weekly = _weekly(db, lesson)
    if weekly.group_id is None:
        raise HTTPException(409, "group_only")
    if lesson.status == "planned":
        raise HTTPException(409, "not_cancelled")
    months.refuse_closed(db, lesson.date)
    if body.date == lesson.date:
        raise HTTPException(422, "invalid")
    if planning.moment(body.date, body.start) <= clock.now():
        raise HTTPException(422, "past")
    end = planning.check_move(db, weekly, lesson, body.date, body.start, body.room_id)
    lesson.moved_from = lesson.moved_from or lesson.date
    lesson.date, lesson.start, lesson.end = body.date, body.start, end
    lesson.room_id = body.room_id
    lesson.status = "planned"
    for row in _rows(db, lesson.id):
        row.mark = row.excused_at = None
    db.commit()
    return _taught(db, lesson)


router.include_router(office)
router.include_router(mine)
