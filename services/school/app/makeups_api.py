"""Make-up times of teachers, and the family's lessons, excuses and bookings."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, lessons, makeups, timetable
from .api import WallClock
from .family_api import _family, parent
from .lessons_api import current_year_start, staff
from .models import (
    Course,
    Enrolment,
    Family,
    Lesson,
    LessonStudent,
    MakeupTime,
    Student,
    Term,
)

router = APIRouter()


class TimeBody(BaseModel):
    date: date
    start: WallClock
    minutes: int = Field(ge=1, le=600)
    room_id: uuid.UUID
    teacher_id: uuid.UUID | None = None  # a teacher: their own


class ExcuseBody(BaseModel):
    student_id: uuid.UUID


class BookingBody(BaseModel):
    lesson_id: uuid.UUID  # the missed one
    makeup_time_id: uuid.UUID


# --- teachers' make-up times -------------------------------------------------------------


def _time_row(session: Session, offered: MakeupTime) -> dict:
    student = session.scalar(
        select(Student.name)
        .join(LessonStudent, LessonStudent.student_id == Student.id)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .where(Lesson.makeup_time_id == offered.id, Lesson.status == "scheduled")
        .limit(1)
    )
    return {
        "id": str(offered.id),
        "date": offered.date,
        "start": offered.starts_at.strftime("%H:%M"),
        "minutes": offered.minutes,
        "status": offered.status,
        "student_name": student,
        **joining.place_row(session, offered.teacher_id, offered.room_id),
    }


@router.get("/makeup-times")
def list_times(
    session: SessionDep,
    teacher_id: uuid.UUID | None = None,
    principal: Principal = Depends(staff),
):
    """Open and booked times from today on; a teacher sees their own."""
    if principal.role == "teacher":
        teacher_id = principal.id
    query = (
        select(MakeupTime)
        .where(MakeupTime.status != "withdrawn", MakeupTime.date >= clock.today())
        .order_by(MakeupTime.date, MakeupTime.starts_at, MakeupTime.id)
    )
    if teacher_id is not None:
        query = query.where(MakeupTime.teacher_id == teacher_id)
    return [_time_row(session, offered) for offered in session.scalars(query)]


@router.post("/makeup-times", status_code=201)
def offer_time(body: TimeBody, session: SessionDep, principal: Principal = Depends(staff)):
    teacher_id = body.teacher_id
    if principal.role == "teacher":
        if teacher_id not in (None, principal.id):
            raise ApiError(403, "forbidden", "Not allowed")
        teacher_id = principal.id
    if teacher_id is None:
        raise ApiError(422, "invalid_request", "A teacher is required", fields=["body.teacher_id"])
    offered = makeups.offer_time(
        session,
        teacher_id=teacher_id,
        room_id=body.room_id,
        day=body.date,
        start=body.start,
        minutes=body.minutes,
    )
    return _time_row(session, offered)


@router.delete("/makeup-times/{time_id}", status_code=204)
def withdraw_time(
    time_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(staff)
):
    """Only an open one; a booked time is given up by cancelling the lesson."""
    timetable.lock(session)
    offered = session.get(MakeupTime, time_id)
    if offered is None or (principal.role == "teacher" and offered.teacher_id != principal.id):
        raise ApiError(404, "makeup_time_not_found", "No such make-up time")
    if offered.status == "booked":
        raise ApiError(409, "makeup_time_taken", "The time is booked")
    offered.status = "withdrawn"


# --- the family's lessons ----------------------------------------------------------------


def _family_row(session: Session, lesson: Lesson, entry: LessonStudent, locked: set) -> dict:
    """One child in one lesson; nothing about anybody else."""
    shown = lessons.row(session, lesson)
    now = clock.now()
    ahead = (
        lesson.status == "scheduled"
        and not shown["started"]
        and lesson_rules.month_of(lesson.date) not in locked
    )
    early = lesson_rules.in_time(lesson.date, lesson.starts_at, now)
    makeup = lesson.origin == "makeup"
    return {
        **shown,
        "student_id": str(entry.student_id),
        "student_name": session.get(Student, entry.student_id).name,
        "mark": entry.mark,
        "note": entry.note,
        "can_excuse": ahead and entry.mark is None and not (makeup and early),
        "excuse_in_time": early,
        "can_cancel_booking": ahead and makeup and early,
    }


def _entitlements(session: Session, family: Family) -> list[dict]:
    students = {s.id: s for s in joining.students_of(session, family.id)}
    everything = lessons.sources(session, list(students))
    result = []
    for source in lesson_rules.entitlements([s for s, _ in everything.values()]):
        lesson = everything[source.lesson_id][1]
        term = session.get(Term, lesson.term_id)
        if term.ends_on < clock.today():
            continue
        entry = session.get(LessonStudent, (lesson.id, source.student_id))
        enrolment = session.get(Enrolment, entry.enrolment_id)
        course = session.get(Course, lesson.course_id)
        result.append(
            {
                "lesson_id": str(lesson.id),
                "student_id": str(source.student_id),
                "student_name": students[source.student_id].name,
                "course": joining.course_brief(course),
                "date": lesson.date,
                "start": lesson.starts_at.strftime("%H:%M"),
                "reason": source.reason,
                "term_end": term.ends_on,
                "times": [
                    _public_time(session, offered)
                    for offered in makeups.bookable_times(session, lesson, enrolment, term)
                ],
            }
        )
    return result


def _public_time(session: Session, offered: MakeupTime) -> dict:
    place = joining.place_row(session, offered.teacher_id, offered.room_id)
    return {
        "makeup_time_id": str(offered.id),
        "date": offered.date,
        "start": offered.starts_at.strftime("%H:%M"),
        "minutes": offered.minutes,
        "teacher_name": place["teacher_name"],
        "room": place["room"],
        "building": place["building"],
    }


def _own_row(session: Session, lesson: Lesson, student_id: uuid.UUID) -> dict:
    session.flush()
    entry = session.get(LessonStudent, (lesson.id, student_id))
    return _family_row(session, lesson, entry, lessons.locked_months(session))


@router.get("/family/lessons")
def my_lessons(session: SessionDep, principal: Principal = Depends(parent)):
    """The own children's lessons of the current school year and after, and make-ups."""
    family = _family(session, principal)
    rows = session.execute(
        select(Lesson, LessonStudent)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Student, Student.id == LessonStudent.student_id)
        .where(Student.family_id == family.id, Lesson.date >= current_year_start(session))
        .order_by(Lesson.date, Lesson.starts_at, Student.name, Lesson.id)
    ).all()
    locked = lessons.locked_months(session)
    left = family.status == "left"
    return {
        "blocked": makeups.blocked(session, family.id),
        "lessons": [_family_row(session, lesson, entry, locked) for lesson, entry in rows],
        "entitlements": [] if left else _entitlements(session, family),
    }


@router.post("/family/lessons/{lesson_id}/excuse")
def excuse(
    lesson_id: uuid.UUID,
    body: ExcuseBody,
    session: SessionDep,
    principal: Principal = Depends(parent),
):
    """24 hours or more before the start it counts as excused, later as not (A11)."""
    timetable.lock(session)
    family = _family(session, principal)
    student = session.get(Student, body.student_id)
    entry = session.get(LessonStudent, (lesson_id, body.student_id))
    if entry is None or student.family_id != family.id:
        raise ApiError(404, "lesson_not_found", "No such lesson")
    lesson = session.get(Lesson, lesson_id)
    lessons.check_open(session, lesson.date)
    if lesson.status == "cancelled":
        raise ApiError(409, "lesson_cancelled", "The lesson is cancelled")
    if lessons.has_started(lesson):
        raise ApiError(409, "lesson_started", "The lesson has started")
    if entry.mark is not None:
        raise ApiError(409, "already_excused", "Excused already")
    now = clock.now()
    if lesson.origin == "makeup" and lesson_rules.in_time(lesson.date, lesson.starts_at, now):
        raise ApiError(409, "lesson_is_makeup", "Cancel the booking instead")
    entry.mark = lesson_rules.excuse_mark(lesson.date, lesson.starts_at, now)
    entry.marked_by, entry.excused_at = "parent", now
    return _own_row(session, lesson, student.id)


@router.post("/family/makeups", status_code=201)
def book_makeup(
    body: BookingBody, session: SessionDep, principal: Principal = Depends(parent)
):
    timetable.lock(session)  # before the family is read: it may be leaving
    family = _family(session, principal)
    lesson = makeups.book(session, family, body.lesson_id, body.makeup_time_id)
    student = lessons.students_of(session, lesson.id)[0].student_id
    return _own_row(session, lesson, student)


@router.post("/family/makeups/{lesson_id}/cancel")
def cancel_makeup(
    lesson_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)
):
    timetable.lock(session)
    family = _family(session, principal)
    lesson = makeups.cancel_booking(session, family, lesson_id)
    student = lessons.students_of(session, lesson.id)[0].student_id
    return _own_row(session, lesson, student)
