"""Cancelling and moving lessons (FR-019)."""

import uuid
from datetime import date, time
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import makeup, timetable
from app.db.models import (
    ClosedDay,
    Course,
    Lesson,
    Participant,
    Student,
    Teacher,
    Term,
    shared,
)
from common import clock, events
from common.web import conflict

By = Literal["teacher", "school"]


def describe(session: Session, lesson: Lesson) -> dict[str, Any]:
    course = session.get(Course, lesson.course_id)
    teacher = session.get(Teacher, lesson.teacher_id)
    assert course and teacher
    students = session.scalars(
        select(Student)
        .join(Participant, Participant.student_id == Student.id)
        .where(Participant.lesson_id == lesson.id)
        .order_by(Student.name)
    )
    return {
        "lesson_id": lesson.id,
        "day": lesson.day,
        "start": lesson.start.strftime("%H:%M"),
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "teacher": teacher.name,
        "students": [{"family_id": s.family_id, "name": s.name} for s in students],
    }


def cancel(
    session: Session, lessons: list[Lesson], by: By, who: str = "system"
) -> list[dict[str, Any]]:
    """Cancels planned lessons and announces them in one event. `who` goes in the audit."""
    timetable.lock(session)
    state = f"cancelled_{by}"
    for lesson in lessons:
        if lesson.state != "planned":
            raise conflict("lesson_not_planned")
        lesson.state = state
        before: dict[str, str | None] = {}
        for participant in session.scalars(
            select(Participant).where(Participant.lesson_id == lesson.id)
        ):
            before[str(participant.id)] = participant.mark
            participant.active = False
            participant.mark = state
        after = dict.fromkeys(before, state)
        shared.record(session, who, "cancellation", lesson.id, before, after)
        makeup.follow_marks(session, lesson)
    session.flush()
    if not lessons:
        return []
    described = [describe(session, x) for x in lessons]
    families = sorted({str(s["family_id"]) for x in described for s in x["students"]})
    events.publish(
        session,
        shared,
        "lessons_cancelled",
        {
            "lessons": described,
            "families": families,
            "by": by,
            "same_day": any(x.day == clock.today() for x in lessons),
        },
    )
    return described


def move(
    session: Session,
    lesson: Lesson,
    day: date,
    start: time,
    teacher_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
) -> Lesson:
    """A cancelled group lesson gets a new date; the same students come."""
    timetable.lock(session)
    if lesson.group_id is None or lesson.state not in ("cancelled_teacher", "cancelled_school"):
        raise conflict("only_cancelled_group_lessons")
    term = session.get(Term, lesson.term_id)
    course = session.get(Course, lesson.course_id)
    assert term and course
    if not term.first_day <= day <= term.last_day:
        raise conflict("outside_term")
    if session.scalar(select(ClosedDay.id).where(ClosedDay.day == day).limit(1)):
        raise conflict("closed_day")
    if timetable.interval(day, start, lesson.minutes)[0] <= clock.now():
        raise conflict("in_the_past")
    slot = timetable.Slot(teacher_id or lesson.teacher_id, room_id or lesson.room_id, start)
    participants = list(
        session.scalars(select(Participant).where(Participant.lesson_id == lesson.id))
    )
    timetable.check(
        session,
        course,
        slot,
        [day],
        students=[p.student_id for p in participants],
        size=len(participants),
        minutes=lesson.minutes,
    )
    new = timetable.new_lesson(
        session,
        term_id=term.id,
        course=course,
        slot=slot,
        day=day,
        group_id=lesson.group_id,
        minutes=lesson.minutes,
    )
    for participant in participants:
        timetable.add_participant(session, new, participant.student_id, participant.enrolment_id)
    lesson.state, lesson.moved_to_id = "moved", new.id
    return new
