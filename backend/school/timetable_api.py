from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.service import get_session
from common.web import fail, found
from school import times, timetable
from school.families import own_family, students_of
from school.models import Course, Family, Lesson, LessonStudent, Place, Slot, Student, Teacher, Term
from school.times import TimeOfDay
from school.views import lessons_out, student_name

router = APIRouter()
office = require("director", "office")
teacher_or_parent = require("teacher", "parent")


class SlotIn(BaseModel):
    term_id: str
    course_id: str
    teacher_id: str
    room_id: str
    weekday: int
    start: TimeOfDay
    minutes: int | None = None


class PlaceIn(BaseModel):
    student_id: str
    start_date: date | None = None
    # Either an existing group time, or the details of a new one.
    slot_id: str | None = None
    slot: SlotIn | None = None


def make_place(session: Session, body: PlaceIn, status: str = "active") -> Place:
    student = found(session, Student, body.student_id)
    if body.slot_id:
        slot = found(session, Slot, body.slot_id)
        term = found(session, Term, slot.term_id)
        start_date = body.start_date or max(term.start, clock.today())
    else:
        if body.slot is None:
            raise fail("missing_time")
        term = found(session, Term, body.slot.term_id)
        course = found(session, Course, body.slot.course_id)
        found(session, Teacher, body.slot.teacher_id)
        start_date = body.start_date or max(term.start, clock.today())
        # A group exists for the whole term; an individual time starts with its student.
        slot = timetable.new_slot(
            session, term, course, body.slot.teacher_id, body.slot.room_id, body.slot.weekday,
            body.slot.start, body.slot.minutes,
            term.start if course.kind == "group" else start_date,
            [body.student_id],
        )
    if unpaid_for(session, student, term):
        raise fail("family_unpaid")
    return timetable.join_slot(session, slot, body.student_id, start_date, status)


def unpaid_for(session: Session, student: Student, term: Term) -> bool:
    """A family behind with an invoice gets no place in a term that has not started."""
    return term.start > clock.today() and found(session, Family, student.family_id).blocked


def place_out(session: Session, place: Place) -> dict[str, Any]:
    return {
        "id": place.id,
        "student_id": place.student_id,
        "student": student_name(found(session, Student, place.student_id)),
        "slot_id": place.slot_id,
        "start_date": str(place.start_date),
        "end_date": str(place.end_date) if place.end_date else None,
        "status": place.status,
    }


def slot_out(session: Session, slot: Slot) -> dict[str, Any]:
    course = found(session, Course, slot.course_id)
    return {
        "id": slot.id,
        "term_id": slot.term_id,
        "course_id": course.id,
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "course_kind": course.kind,
        "teacher_id": slot.teacher_id,
        "teacher": found(session, Teacher, slot.teacher_id).name,
        "room_id": slot.room_id,
        "weekday": slot.weekday,
        "start": times.text(slot.start),
        "minutes": slot.minutes,
        "places": [place_out(session, p) for p in timetable.places_on(session, slot.id)],
    }


@router.get("/slots", dependencies=[Depends(office)])
def slots(term_id: str, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(Slot).where(Slot.term_id == term_id).order_by(Slot.weekday, Slot.start)
    found_ = [slot_out(session, s) for s in session.scalars(query)]
    # An individual time whose student left is history, not a time to fill.
    return [s for s in found_ if s["places"] or s["course_kind"] == "group"]


@router.post("/slots", status_code=201, dependencies=[Depends(office)])
def add_group_time(body: SlotIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    course = found(session, Course, body.course_id)
    if course.kind != "group":
        raise fail("not_a_group")
    term = found(session, Term, body.term_id)
    found(session, Teacher, body.teacher_id)
    slot = timetable.new_slot(
        session, term, course, body.teacher_id, body.room_id, body.weekday, body.start,
        None, term.start,
    )
    session.commit()
    return slot_out(session, slot)


@router.post("/places", status_code=201, dependencies=[Depends(office)])
def add_place(body: PlaceIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    place = make_place(session, body)
    session.commit()
    return place_out(session, place)


class EndIn(BaseModel):
    end_date: date


@router.post("/places/{place_id}/end", dependencies=[Depends(office)])
def end(place_id: str, body: EndIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    place = found(session, Place, place_id)
    if place.status != "active":
        raise fail("not_active")
    timetable.end_place(session, place, body.end_date)
    for hook in AFTER_PLACE_ENDS:
        hook(session, place)
    session.commit()
    return place_out(session, place)


# The waiting list of 006 wants to know when a place becomes free.
AFTER_PLACE_ENDS: list = []


@router.get("/timetable", dependencies=[Depends(office)])
def week(
    week_of: date,
    teacher_id: str = "",
    room_id: str = "",
    session: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    monday = week_of - timedelta(days=week_of.weekday())
    query = select(Lesson).where(Lesson.date >= monday, Lesson.date < monday + timedelta(days=7))
    if teacher_id:
        query = query.where(Lesson.teacher_id == teacher_id)
    if room_id:
        query = query.where(Lesson.room_id == room_id)
    return lessons_out(session, session.scalars(query))


@router.get("/places/{place_id}/lessons", dependencies=[Depends(office)])
def place_lessons(
    place_id: str, session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    query = (
        select(Lesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(LessonStudent.place_id == place_id)
    )
    return lessons_out(session, session.scalars(query))


def held_lesson_ids():
    """Lessons of reservations are nobody's business until accepted."""
    return (
        select(LessonStudent.lesson_id)
        .join(Place, Place.id == LessonStudent.place_id)
        .where(Place.status == "held")
    )


@router.get("/my/lessons")
def my_lessons(
    since: date | None = None,
    until: date | None = None,
    principal: Principal = Depends(teacher_or_parent),
    session: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    since = since or clock.today() - timedelta(days=14)
    until = until or clock.today() + timedelta(days=42)
    query = select(Lesson).where(Lesson.date >= since, Lesson.date <= until)
    mine: set[str] | None = None
    held = (
        select(LessonStudent.id)
        .join(Place, Place.id == LessonStudent.place_id)
        .where(Place.status == "held")
    )
    if principal.role == "teacher":
        query = query.where(Lesson.teacher_id == principal.id)
    else:
        mine = {s.id for s in students_of(session, own_family(session, principal).id)}
        query = query.where(
            Lesson.id.in_(
                select(LessonStudent.lesson_id).where(
                    LessonStudent.student_id.in_(mine), LessonStudent.id.not_in(held)
                )
            )
        )
    result = lessons_out(session, session.scalars(query), mine)
    if principal.role == "teacher":
        # A group is shown even with no one on it; an individual hold is not.
        waiting = set(session.scalars(held_lesson_ids()))
        result = [x for x in result if x["id"] not in waiting or x["course_kind"] == "group"]
    return result
