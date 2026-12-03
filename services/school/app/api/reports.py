"""The school's numbers for the director and the office (FR-042)."""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.db.models import (
    Application,
    Building,
    ClosedDay,
    Course,
    Enrolment,
    Lesson,
    OpeningHours,
    Participant,
    Room,
    Teacher,
)
from app.domain.locks import COUNTED
from common.api import Tx
from common.auth import require

router = APIRouter(prefix="/reports", dependencies=[Depends(require("office"))])


def _minutes(opens, closes) -> int:
    return (closes.hour - opens.hour) * 60 + closes.minute - opens.minute


@router.get("/students")
def students(term_id: uuid.UUID, session: Tx) -> list[dict[str, Any]]:
    """Students with a place in the term, and the waiting list as it is now."""
    studying = dict(
        session.execute(
            select(Enrolment.course_id, func.count(Enrolment.student_id.distinct()))
            .where(Enrolment.term_id == term_id, Enrolment.state.in_(("active", "ended")))
            .group_by(Enrolment.course_id)
        ).all()
    )
    waiting = dict(
        session.execute(
            select(Application.course_id, func.count())
            .where(Application.state == "waiting")
            .group_by(Application.course_id)
        ).all()
    )
    courses = session.scalars(select(Course).order_by(Course.instrument, Course.name_cs))
    return [
        {
            "instrument": c.instrument,
            "course_cs": c.name_cs,
            "course_en": c.name_en,
            "students": studying.get(c.id, 0),
            "waiting": waiting.get(c.id, 0),
        }
        for c in courses
        if c.id in studying or c.id in waiting
    ]


@router.get("/rooms")
def rooms(week: date, session: Tx) -> list[dict[str, Any]]:
    """Booked time against opening time, Monday to Sunday of the week given."""
    monday = week - timedelta(days=week.weekday())
    days = [monday + timedelta(days=n) for n in range(7)]
    closed = set(session.scalars(select(ClosedDay.day).where(ClosedDay.day.in_(days))))
    hours: dict[uuid.UUID, int] = {}
    for window in session.scalars(select(OpeningHours)):
        if days[window.weekday] not in closed:
            hours[window.building_id] = hours.get(window.building_id, 0) + _minutes(
                window.opens, window.closes
            )
    booked = dict(
        session.execute(
            select(Lesson.room_id, func.sum(Lesson.minutes))
            .where(Lesson.state == "planned", Lesson.day >= days[0], Lesson.day <= days[-1])
            .group_by(Lesson.room_id)
        ).all()
    )
    query = (
        select(Room, Building.name)
        .join(Building, Building.id == Room.building_id)
        .order_by(Building.name, Room.name)
    )
    return [
        {
            "building": building,
            "room": room.name,
            "booked_minutes": int(booked.get(room.id, 0)),
            "open_minutes": hours.get(room.building_id, 0),
        }
        for room, building in session.execute(query)
    ]


@router.get("/lessons")
def outcomes(term_id: uuid.UUID, session: Tx) -> list[dict[str, Any]]:
    """Per course: lessons somebody attended, students' absences, and cancelled lessons."""
    rows = session.execute(
        select(Lesson.id, Lesson.course_id, Lesson.state, Participant.mark)
        .outerjoin(Participant, Participant.lesson_id == Lesson.id)
        .where(Lesson.term_id == term_id)
    ).all()
    held: dict[uuid.UUID, set[uuid.UUID]] = {}
    cancelled: dict[uuid.UUID, set[uuid.UUID]] = {}
    marks: dict[tuple[uuid.UUID, str], int] = {}
    for lesson_id, course_id, state, mark in rows:
        held.setdefault(course_id, set())
        cancelled.setdefault(course_id, set())
        if state in ("cancelled_teacher", "cancelled_school"):
            cancelled[course_id].add(lesson_id)
        elif state == "planned" and mark:
            if mark == "attended":
                held[course_id].add(lesson_id)
            marks[(course_id, mark)] = marks.get((course_id, mark), 0) + 1
    courses = session.scalars(select(Course).order_by(Course.name_cs))
    return [
        {
            "course_cs": c.name_cs,
            "course_en": c.name_en,
            "held": len(held[c.id]),
            "excused": marks.get((c.id, "excused"), 0),
            "not_excused": marks.get((c.id, "not_excused"), 0),
            "cancelled": len(cancelled[c.id]),
        }
        for c in courses
        if c.id in held
    ]


@router.get("/teacher-hours")
def teacher_hours(
    session: Tx, month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
) -> list[dict[str, Any]]:
    """Counted as for pay, whether or not the month is closed."""
    first = date.fromisoformat(f"{month}-01")
    following = (first + timedelta(days=32)).replace(day=1)
    counted = select(Participant.lesson_id).where(Participant.mark.in_(COUNTED))
    query = (
        select(Teacher.name, Lesson.teacher_id, Lesson.group_id, Lesson.minutes)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .where(
            Lesson.state == "planned",
            Lesson.day >= first,
            Lesson.day < following,
            Lesson.id.in_(counted),
        )
        .order_by(Teacher.name)
    )
    found: dict[uuid.UUID, dict[str, Any]] = {}
    for name, teacher_id, group_id, minutes in session.execute(query):
        line = found.setdefault(
            teacher_id, {"teacher": name, "individual_minutes": 0, "group_minutes": 0}
        )
        line["group_minutes" if group_id else "individual_minutes"] += minutes
    return list(found.values())
