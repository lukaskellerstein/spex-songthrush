"""The director's numbers that come from the school: students, rooms and lesson outcomes."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from common.auth import require
from common.service import get_session
from common.web import found
from school.models import (
    Application,
    Building,
    Course,
    Lesson,
    LessonStudent,
    OpeningHours,
    Place,
    Room,
    Slot,
    Term,
)

router = APIRouter(dependencies=[Depends(require("director", "office"))])


@router.get("/numbers/students")
def students(term_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    """Each student counts once per course and once per instrument."""
    found(session, Term, term_id)
    rows = session.execute(
        select(Slot.course_id, Place.student_id)
        .join(Place, Place.slot_id == Slot.id)
        .where(Slot.term_id == term_id, Place.status.in_(["active", "ended"]),
               or_(Place.end_date.is_(None), Place.end_date > Place.start_date))
    ).all()
    courses = session.scalars(select(Course).order_by(Course.name_cs)).all()
    waiting: dict[str, int] = {}
    for course_id in session.scalars(
        select(Application.course_id).where(Application.status == "waiting")
    ):
        waiting[course_id] = waiting.get(course_id, 0) + 1
    per_course: dict[str, set[str]] = {}
    for course_id, student_id in rows:
        per_course.setdefault(course_id, set()).add(student_id)
    instruments: dict[str, set[str]] = {}
    instrument_waiting: dict[str, int] = {}
    for course in courses:
        if course.instrument:
            instruments.setdefault(course.instrument, set()).update(
                per_course.get(course.id, set()))
            instrument_waiting[course.instrument] = (
                instrument_waiting.get(course.instrument, 0) + waiting.get(course.id, 0))
    return {
        "courses": [
            {"course": c.name_cs, "students": len(per_course.get(c.id, ())),
             "waiting": waiting.get(c.id, 0)}
            for c in courses
        ],
        "instruments": [
            {"instrument": name, "students": len(ids), "waiting": instrument_waiting[name]}
            for name, ids in sorted(instruments.items())
        ],
    }


@router.get("/numbers/rooms")
def rooms(week_of: date, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    """Booked hours of a week as a share of the building's open hours."""
    monday = week_of - timedelta(days=week_of.weekday())
    lessons = session.scalars(
        select(Lesson).where(
            Lesson.date >= monday, Lesson.date <= monday + timedelta(days=6),
            Lesson.status == "planned",
            # A free make-up time with nobody on it is not a booking.
            Lesson.id.in_(select(LessonStudent.lesson_id)),
        )
    ).all()
    result = []
    query = select(Room, Building).join(Building, Building.id == Room.building_id)
    for room, building in session.execute(query.order_by(Building.name, Room.name)):
        open_minutes = sum(
            h.end - h.start for h in session.scalars(
                select(OpeningHours).where(OpeningHours.building_id == building.id))
        )
        booked = sum(x.minutes for x in lessons if x.room_id == room.id)
        result.append({
            "room": room.name, "building": building.name,
            "booked_hours": round(booked / 60, 2), "open_hours": round(open_minutes / 60, 2),
            "percent": round(100 * booked / open_minutes) if open_minutes else 0,
        })
    return result


@router.get("/numbers/lessons")
def outcomes(term_id: str, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    """Per course. A group lesson is counted per student for the marks, once if cancelled."""
    found(session, Term, term_id)
    courses = session.scalars(select(Course).order_by(Course.name_cs)).all()
    counts = {
        c.id: dict.fromkeys(("held", "excused", "not_excused", "cancelled"), 0) for c in courses
    }
    lessons = session.scalars(select(Lesson).where(Lesson.term_id == term_id)).all()
    marks: dict[str, list[str | None]] = {}
    for lesson_id, mark in session.execute(
        select(LessonStudent.lesson_id, LessonStudent.mark)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .where(Lesson.term_id == term_id)
    ):
        marks.setdefault(lesson_id, []).append(mark)
    for lesson in lessons:
        mine = marks.get(lesson.id)
        if not mine:
            continue
        row = counts[lesson.course_id]
        if lesson.status != "planned":
            row["cancelled"] += 1
            continue
        row["held"] += mine.count("attended")
        row["excused"] += mine.count("excused")
        row["not_excused"] += mine.count("not_excused")
    return [{"course": c.name_cs, **counts[c.id]} for c in courses]
