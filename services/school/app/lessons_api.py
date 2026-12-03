"""Staff timetables and what is done with lessons, and the month close for billing."""

import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox
from songthrush_common.auth import Principal, require, require_service
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, lessons, makeups, timetable
from .api import Office, WallClock
from .forms import FreeText
from .models import (
    Course,
    Enrolment,
    Family,
    Lesson,
    LessonStudent,
    Student,
    Term,
)

router = APIRouter()

staff = require("office", "teacher")
teaching = require("teacher")

MAX_RANGE = timedelta(days=400)


def _own(principal: Principal) -> uuid.UUID | None:
    """A teacher sees and changes only their own lessons (INV-4)."""
    return principal.id if principal.role == "teacher" else None


def current_year_start(session: Session) -> date:
    """The first day of the latest school year that has begun, else today."""
    today = clock.today()
    started = session.scalar(
        select(Term.starts_on)
        .where(Term.number == 1, Term.starts_on <= today)
        .order_by(Term.starts_on.desc())
        .limit(1)
    )
    return started or today


def _check_range(first: date, last: date) -> None:
    if not first <= last <= first + min(MAX_RANGE, date.max - first):
        raise ApiError(422, "range_invalid", "The dates are reversed or too far apart")


def _contacts(session: Session, entry: LessonStudent, principal: Principal) -> dict:
    """A teacher gets the name, the parents' phone and email, and the notes: no more."""
    student = session.get(Student, entry.student_id)
    family = session.get(Family, student.family_id)
    shown = {
        "student_id": str(student.id),
        "name": student.name,
        "phone": family.phone,
        # An erased family's stored address is a placeholder.
        "email": "" if family.erased_at else family.email,
    }
    if principal.role != "teacher":
        shown["family_id"] = str(family.id)
    return shown


def _staff_row(session: Session, lesson: Lesson, principal: Principal, locked: set) -> dict:
    return {
        **lessons.row(session, lesson),
        "locked": lesson_rules.month_of(lesson.date) in locked,
        "students": [
            {
                **_contacts(session, entry, principal),
                "mark": entry.mark,
                "note": entry.note,
                "marked_by": entry.marked_by,
            }
            for entry in lessons.students_of(session, lesson.id)
        ],
    }


def _one(session: Session, lesson: Lesson, principal: Principal) -> dict:
    session.flush()
    return _staff_row(session, lesson, principal, lessons.locked_months(session))


# --- the timetable -----------------------------------------------------------------------


@router.get("/lessons")
def timetable_of(
    session: SessionDep,
    first: date = Query(alias="from"),
    last: date = Query(alias="to"),
    teacher_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    building_id: uuid.UUID | None = None,
    principal: Principal = Depends(staff),
):
    """The office sees all, filtered; a teacher their own, from the current school year."""
    _check_range(first, last)
    if principal.role == "teacher":
        teacher_id = principal.id
        first = max(first, current_year_start(session))
    query = (
        select(Lesson)
        .where(Lesson.date >= first, Lesson.date <= last)
        .order_by(Lesson.date, Lesson.starts_at, Lesson.room_id, Lesson.id)
    )
    if teacher_id is not None:
        query = query.where(Lesson.teacher_id == teacher_id)
    if room_id is not None:
        query = query.where(Lesson.room_id == room_id)
    locked = lessons.locked_months(session)
    rows = [_staff_row(session, lesson, principal, locked) for lesson in session.scalars(query)]
    if building_id is not None:
        rows = [row for row in rows if row["building_id"] == str(building_id)]
    return rows


@router.get("/teaching/students")
def my_students(session: SessionDep, principal: Principal = Depends(teaching)):
    """Students with a lesson with this teacher now ahead or in the current school year."""
    rows = session.execute(
        select(Lesson, LessonStudent)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Student, Student.id == LessonStudent.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(
            Lesson.teacher_id == principal.id,
            Lesson.date >= current_year_start(session),
            Family.erased_at.is_(None),
        )
        .order_by(Lesson.date.desc(), Lesson.starts_at.desc())
    ).all()
    students: dict[uuid.UUID, dict] = {}
    for lesson, entry in rows:
        if entry.student_id not in students:
            students[entry.student_id] = {**_contacts(session, entry, principal), "notes": []}
        if entry.note:
            students[entry.student_id]["notes"].append({"date": lesson.date, "note": entry.note})
    return sorted(students.values(), key=lambda s: (s["name"], s["student_id"]))


# --- marks and cancelling ----------------------------------------------------------------


class MarkBody(BaseModel):
    student_id: uuid.UUID
    mark: Literal["attended", "excused", "not_excused"]
    note: FreeText | None = None  # None keeps the note


class MarksBody(BaseModel):
    students: list[MarkBody] = Field(min_length=1, max_length=500)


class CancelBody(BaseModel):
    by: Literal["teacher", "school"]
    note: FreeText | None = None


class BulkCancelBody(BaseModel):
    first: date = Field(alias="from")
    last: date = Field(alias="to")
    by: Literal["teacher", "school"]
    teacher_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _teacher_named(self):
        if self.by == "teacher" and self.teacher_id is None:
            raise ValueError("teacher_id is required")
        return self


@router.put("/lessons/{lesson_id}/marks")
def mark_lesson(
    lesson_id: uuid.UUID,
    body: MarksBody,
    session: SessionDep,
    principal: Principal = Depends(staff),
):
    """Marking a cancelled lesson that has started makes it take place again."""
    timetable.lock(session)
    lesson = lessons.found(session, lesson_id, _own(principal))
    lessons.mark(session, lesson, [(s.student_id, s.mark, s.note) for s in body.students])
    return _one(session, lesson, principal)


@router.post("/lessons/{lesson_id}/cancel")
def cancel_lesson(
    lesson_id: uuid.UUID,
    body: CancelBody,
    session: SessionDep,
    principal: Principal = Depends(staff),
):
    """A teacher cancels only an own lesson that has started, and only as the teacher."""
    timetable.lock(session)
    lesson = lessons.found(session, lesson_id, _own(principal))
    if principal.role == "teacher":
        if body.by != "teacher":
            raise ApiError(403, "forbidden", "Not allowed")
        lessons.check_open(session, lesson.date)
        if not lessons.has_started(lesson):
            raise ApiError(409, "lesson_not_started", "The lesson has not started")
    lessons.cancel(session, lesson, body.by, body.note)
    return _one(session, lesson, principal)


@router.post("/cancellations", dependencies=Office)
def cancel_range(body: BulkCancelBody, session: SessionDep):
    """A teacher's illness, or the school closing: every lesson of those days at once.

    Lessons that staff have marked stay. Open make-up times of the days are withdrawn.
    """
    _check_range(body.first, body.last)
    timetable.lock(session)
    months = lesson_rules.months_between(body.first, body.last)
    if lessons.locked_months(session).intersection(months):
        raise lessons.month_closed()
    query = (
        select(Lesson)
        .where(Lesson.date >= body.first, Lesson.date <= body.last, Lesson.status == "scheduled")
        .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
    )
    if body.teacher_id is not None:
        query = query.where(Lesson.teacher_id == body.teacher_id)
    cancelled = 0
    for lesson in session.scalars(query).all():
        if any(e.marked_by == "staff" for e in lessons.students_of(session, lesson.id)):
            continue
        lessons.cancel(session, lesson, body.by)
        cancelled += 1
    # After the lessons: a time a parent gave up earlier is open again and goes too.
    withdrawn = makeups.withdraw_times(session, body.first, body.last, body.teacher_id)
    return {"cancelled": cancelled, "withdrawn": withdrawn}


# --- group lessons to move ---------------------------------------------------------------


class MoveBody(BaseModel):
    date: date
    start: WallClock
    room_id: uuid.UUID


def _moved_from():
    return select(Lesson.source_lesson_id).where(
        Lesson.origin == "moved", Lesson.source_lesson_id.is_not(None)
    )


@router.get("/lessons/to-move")
def to_move(session: SessionDep, principal: Principal = Depends(require("office"))):
    """Cancelled group lessons that have no new date yet (A13), of groups with members."""
    rows = session.scalars(
        select(Lesson)
        .where(
            Lesson.kind == "group",
            Lesson.status == "cancelled",
            Lesson.id.not_in(_moved_from()),
            Lesson.group_id.in_(
                select(Enrolment.group_id).where(
                    Enrolment.status == "active", Enrolment.group_id.is_not(None)
                )
            ),
        )
        .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
    )
    locked = lessons.locked_months(session)
    result = []
    for lesson in rows:
        row = _staff_row(session, lesson, principal, locked)
        # A lesson of a closed month stays as it is (A10).
        result.append({**row, "movable": not row["locked"]})
    return result


@router.post("/lessons/{lesson_id}/move", status_code=201)
def move_lesson(
    lesson_id: uuid.UUID,
    body: MoveBody,
    session: SessionDep,
    principal: Principal = Depends(require("office")),
):
    """A new lesson for a cancelled group lesson: same teacher and students."""
    timetable.lock(session)
    source = lessons.found(session, lesson_id)
    already = session.scalar(
        select(Lesson.id).where(Lesson.source_lesson_id == source.id, Lesson.origin == "moved")
    )
    if source.kind != "group" or source.status != "cancelled" or already:
        raise ApiError(409, "not_movable", "Not a cancelled group lesson waiting to be moved")
    makeups.check_future_teaching_day(session, body.date, body.start)
    lessons.check_open(session, source.date, body.date)

    # The students of the cancelled lesson who stay, and members who started by then.
    theirs = [e.enrolment_id for e in lessons.students_of(session, source.id)]
    members = session.scalars(
        select(Enrolment)
        .where(
            Enrolment.group_id == source.group_id,
            Enrolment.status == "active",
            Enrolment.id.in_(theirs) | (Enrolment.start_date <= body.date),
        )
        .order_by(Enrolment.created_at, Enrolment.id)
    ).all()
    students = {e.student_id: e.id for e in members}
    if not students:
        raise ApiError(409, "not_movable", "The group has no students")
    course = session.get(Course, source.course_id)
    teacher, room = timetable.place(
        session,
        timetable.Needs(course.kind, course.instrument, course.size_limit),
        teacher_id=source.teacher_id,
        room_id=body.room_id,
        start=body.start,
        minutes=source.minutes,
        dates=[body.date],
        student_ids=list(students),
        new_lesson=True,
    )
    lesson = Lesson(
        id=uuid.uuid4(),
        kind="group",
        origin="moved",
        course_id=source.course_id,
        term_id=source.term_id,
        group_id=source.group_id,
        teacher_id=teacher.id,
        room_id=room.id,
        date=body.date,
        starts_at=body.start,
        minutes=source.minutes,
        status="scheduled",
        source_lesson_id=source.id,
    )
    session.add(lesson)
    session.flush()
    session.add_all(
        LessonStudent(lesson_id=lesson.id, student_id=student, enrolment_id=enrolment)
        for student, enrolment in students.items()
    )
    session.flush()
    shown = lessons.row(session, lesson)
    outbox.publish(
        session,
        "school.lesson_moved",
        {
            "lesson_id": lesson.id,
            "families": lessons.family_refs(session, lesson),
            "old_starts_at": lessons.starts_iso(source),
            "new_starts_at": joining.starts_at(body.date, body.start).isoformat(),
            "room": shown["room"],
            "building": shown["building"],
        },
    )
    return _one(session, lesson, principal)


# --- month close -------------------------------------------------------------------------


@router.post("/internal/months/{month}/close", dependencies=[Depends(require_service)])
def close_month(month: str, session: SessionDep):
    return lessons.close_month(session, month)
