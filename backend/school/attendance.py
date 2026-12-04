"""Marks, notes, excuses, cancelling and moving."""

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.service import get_session
from common.web import fail, found
from school import families, joining, notify, timetable
from school.models import (
    ClosedMonth,
    Course,
    Lesson,
    LessonStudent,
    Room,
    Student,
    Teacher,
)
from school.times import TimeOfDay, moment
from school.views import lessons_out, student_name

router = APIRouter()
office = require("director", "office")
lesson_staff = require("director", "office", "teacher")
parent_only = require("parent")

EXCUSE_NOTICE = timedelta(hours=24)
Day = date

# Make-up rules (009) listen to these.
AFTER_MARK: list = []
AFTER_CANCEL: list = []
AFTER_RESTORE: list = []
AFTER_EXCUSE: list = []


def check_open_month(session: Session, day: date) -> None:
    if session.get(ClosedMonth, f"{day:%Y-%m}"):
        raise fail("month_closed")


def own_lesson(session: Session, principal: Principal, lesson_id: str) -> Lesson:
    lesson = found(session, Lesson, lesson_id)
    if principal.role == "teacher" and lesson.teacher_id != principal.id:
        raise fail("not_allowed", 403)
    return lesson


def entry_of(session: Session, lesson_id: str, student_id: str) -> LessonStudent:
    entry = session.scalar(
        select(LessonStudent).where(
            LessonStudent.lesson_id == lesson_id, LessonStudent.student_id == student_id
        )
    )
    if entry is None:
        raise fail("not_found", 404)
    return entry


class MarkIn(BaseModel):
    mark: Literal["attended", "excused", "not_excused"] | None = None
    note: str | None = Field(default=None, max_length=2000)


@router.put("/lessons/{lesson_id}/students/{student_id}")
def mark(
    lesson_id: str,
    student_id: str,
    body: MarkIn,
    principal: Principal = Depends(lesson_staff),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Send only what changes: a mark, a note, or both."""
    lesson = own_lesson(session, principal, lesson_id)
    entry = entry_of(session, lesson_id, student_id)
    if "mark" in body.model_fields_set:
        check_open_month(session, lesson.date)
        if lesson.status != "planned":
            raise fail("lesson_cancelled")
        if body.mark is not None and moment(lesson.date, lesson.start) > clock.now():
            raise fail("lesson_not_started")
        entry.mark = body.mark
        session.flush()
        for hook in AFTER_MARK:
            hook(session, lesson, entry)
    if body.note is not None:
        entry.note = body.note
    session.commit()
    return lessons_out(session, [lesson])[0]


class Excuse(BaseModel):
    student_id: str


@router.post("/my/lessons/{lesson_id}/excuse")
def excuse(
    lesson_id: str,
    body: Excuse,
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    families.own_student(session, principal, body.student_id)
    lesson = found(session, Lesson, lesson_id)
    entry = entry_of(session, lesson_id, body.student_id)
    now = clock.now()
    start = moment(lesson.date, lesson.start)
    if lesson.status != "planned" or start <= now:
        raise fail("too_late_to_excuse")
    if entry.excused_at is not None:
        raise fail("already_excused")
    check_open_month(session, lesson.date)
    entry.excused_at = now
    entry.mark = "excused" if start - now >= EXCUSE_NOTICE else "not_excused"
    session.flush()
    for hook in AFTER_EXCUSE:
        hook(session, lesson, entry)
    session.commit()
    return {"mark": entry.mark}


def cancel_lesson(session: Session, lesson: Lesson, by: str) -> None:
    check_open_month(session, lesson.date)
    if lesson.status != "planned":
        raise fail("lesson_cancelled")
    if lesson.kind != "makeup" and any(
        e.mark == "attended" for e in entries(session, lesson.id)
    ):
        raise fail("lesson_already_held")
    lesson.status = f"cancelled_{by}"
    lesson.cancelled_at = clock.now()
    session.flush()
    course = found(session, Course, lesson.course_id)
    for entry in entries(session, lesson.id):
        student = found(session, Student, entry.student_id)
        notify.family(
            session, student.family_id, "cancellation",
            {
                "student": student_name(student),
                "course_cs": course.name_cs,
                "course_en": course.name_en,
                "date": str(lesson.date),
                "time": f"{lesson.start // 60:02d}:{lesson.start % 60:02d}",
                "teacher": found(session, Teacher, lesson.teacher_id).name,
                "by": by,
            },
        )
    for hook in AFTER_CANCEL:
        hook(session, lesson)


def entries(session: Session, lesson_id: str) -> list[LessonStudent]:
    query = select(LessonStudent).where(LessonStudent.lesson_id == lesson_id)
    return list(session.scalars(query))


class Cancel(BaseModel):
    by: Literal["teacher", "school"]


@router.post("/lessons/{lesson_id}/cancel")
def cancel(
    lesson_id: str,
    body: Cancel,
    principal: Principal = Depends(lesson_staff),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    lesson = own_lesson(session, principal, lesson_id)
    if principal.role == "teacher" and body.by != "teacher":
        raise fail("not_allowed", 403)
    cancel_lesson(session, lesson, body.by)
    session.commit()
    return lessons_out(session, [lesson])[0]


@router.post("/lessons/{lesson_id}/restore")
def restore(
    lesson_id: str,
    principal: Principal = Depends(lesson_staff),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Undo a cancellation made by mistake."""
    lesson = own_lesson(session, principal, lesson_id)
    check_open_month(session, lesson.date)
    if lesson.status == "planned":
        raise fail("wrong_state")
    if session.scalar(select(Lesson.id).where(Lesson.moved_from_id == lesson.id)):
        raise fail("lesson_moved")
    students = [e.student_id for e in entries(session, lesson.id)]
    timetable.check_clashes(
        session, [lesson.date], lesson.start, lesson.minutes, lesson.teacher_id, lesson.room_id,
        students, ignore=[lesson.id],
    )
    for hook in AFTER_RESTORE:
        hook(session, lesson)
    lesson.status, lesson.cancelled_at = "planned", None
    session.commit()
    return lessons_out(session, [lesson])[0]


class Ill(BaseModel):
    first: Day
    last: Day


@router.post("/teachers/{teacher_id}/ill", dependencies=[Depends(office)])
def teacher_ill(
    teacher_id: str, body: Ill, session: Session = Depends(get_session)
) -> dict[str, int]:
    found(session, Teacher, teacher_id)
    if body.last < body.first:
        raise fail("end_before_start")
    lessons = session.scalars(
        select(Lesson).where(
            Lesson.teacher_id == teacher_id, Lesson.date >= body.first, Lesson.date <= body.last,
            Lesson.status == "planned",
        ).order_by(Lesson.date, Lesson.start)
    ).all()
    cancelled = 0
    for lesson in lessons:
        present = entries(session, lesson.id)
        if not present:
            if lesson.kind == "makeup":  # a free time nobody booked just goes away
                session.delete(lesson)
            continue
        if any(e.mark == "attended" for e in present):
            continue
        cancel_lesson(session, lesson, "teacher")
        cancelled += 1
    session.commit()
    return {"cancelled": cancelled}


class Move(BaseModel):
    date: Day
    start: TimeOfDay
    room_id: str


@router.post("/lessons/{lesson_id}/move", status_code=201, dependencies=[Depends(office)])
def move(
    lesson_id: str, body: Move, session: Session = Depends(get_session)
) -> dict[str, Any]:
    old = found(session, Lesson, lesson_id)
    course = found(session, Course, old.course_id)
    if course.kind != "group" or old.status == "planned" or old.kind != "regular":
        raise fail("only_cancelled_group_lessons_move")
    if session.scalar(
        select(Lesson.id).where(Lesson.moved_from_id == old.id, Lesson.status == "planned")
    ):
        raise fail("lesson_moved")
    check_open_month(session, body.date)
    term = joining.term_of(session, body.date)
    room = found(session, Room, body.room_id)
    students = [e.student_id for e in entries(session, old.id)]
    timetable.check_room(session, course, old.teacher_id, room)
    if len(students) > room.capacity:
        raise fail("room_too_small")
    timetable.check_hours(
        session, old.teacher_id, room, body.date.weekday(), body.start, old.minutes
    )
    timetable.check_clashes(
        session, [body.date], body.start, old.minutes, old.teacher_id, room.id, students
    )
    new = Lesson(
        term_id=term.id, course_id=course.id, teacher_id=old.teacher_id, room_id=room.id,
        date=body.date, start=body.start, minutes=old.minutes, moved_from_id=old.id,
    )
    session.add(new)
    session.flush()
    for entry in entries(session, old.id):
        session.add(LessonStudent(
            lesson_id=new.id, student_id=entry.student_id, place_id=entry.place_id
        ))
    session.commit()
    return lessons_out(session, [new])[0]


def month_closed(session: Session, p: dict[str, Any]) -> None:
    if session.get(ClosedMonth, p["month"]) is None:
        session.add(ClosedMonth(month=p["month"]))
