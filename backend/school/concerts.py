"""Student concerts: the program, the bookings and the lessons that give way."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.service import get_session
from common.web import fail, found
from school import attendance, families, timetable
from school.models import (
    Building,
    Concert,
    ConcertItem,
    Lesson,
    LessonStudent,
    Place,
    Room,
    Student,
    Teacher,
)
from school.times import TimeOfDay, moment, text
from school.views import student_name

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")
Day = date


def items_of(session: Session, concert_id: str) -> list[ConcertItem]:
    query = select(ConcertItem).where(ConcertItem.concert_id == concert_id)
    return list(session.scalars(query.order_by(ConcertItem.position)))


def overlaps(concert: Concert, start: int, end: int) -> bool:
    return start < concert.start + concert.minutes and concert.start < end


def near(session: Session, concert: Concert, room_id: str, start: int, end: int) -> bool:
    """Too close in another building for a teacher to get there."""
    here = found(session, Room, concert.room_id).building_id
    if found(session, Room, room_id).building_id == here:
        return False
    gap = max(concert.start - end, start - (concert.start + concert.minutes))
    return gap < timetable.TRAVEL_MINUTES


def booked(
    session: Session, day: date, start: int, end: int, teacher_id: str, room_id: str
) -> None:
    """The timetable asks before it books a single time."""
    query = select(Concert).where(Concert.date == day, Concert.status == "confirmed")
    for concert in session.scalars(query):
        plays = teacher_id in {i.teacher_id for i in items_of(session, concert.id)}
        if room_id == concert.room_id and overlaps(concert, start, end):
            raise fail("concert_then")
        if plays and (overlaps(concert, start, end)
                      or near(session, concert, room_id, start, end)):
            raise fail("concert_then")


timetable.EXTRA_BOOKINGS.append(booked)


def clashing(session: Session, concert: Concert) -> list[Lesson]:
    """Lessons in the hall, of a program teacher or of a performing student at that time."""
    items = items_of(session, concert.id)
    teachers = {i.teacher_id for i in items}
    students = {i.student_id for i in items}
    query = select(Lesson).where(Lesson.date == concert.date, Lesson.status == "planned")
    result = []
    for lesson in session.scalars(query.order_by(Lesson.start)):
        start, end = lesson.start, lesson.start + lesson.minutes
        theirs = lesson.teacher_id in teachers
        if overlaps(concert, start, end):
            performing = session.scalar(
                select(LessonStudent.id).where(
                    LessonStudent.lesson_id == lesson.id,
                    LessonStudent.student_id.in_(students),
                ).limit(1)
            )
            if theirs or performing or lesson.room_id == concert.room_id:
                result.append(lesson)
        elif theirs and near(session, concert, lesson.room_id, start, end):
            result.append(lesson)
    return result


def make_way(session: Session, concert: Concert) -> int:
    """Cancel what clashes, as the school. Safe to run again."""
    count = 0
    for lesson in clashing(session, concert):
        entries = attendance.entries(session, lesson.id)
        if not entries and lesson.kind == "makeup":
            session.delete(lesson)  # a free make-up time nobody has booked
            continue
        held = any(
            e.place_id and session.get_one(Place, e.place_id).status == "held" for e in entries
        )
        if held:
            continue  # a reservation: dealt with once the family has accepted
        try:
            attendance.cancel_lesson(session, lesson, "school")
            count += 1
        except HTTPException:
            continue  # already held, or its month is closed
    session.flush()
    return count


def keep_clear(session: Session) -> None:
    """Every minute: weekly times made after a concert was confirmed give way too."""
    query = select(Concert).where(Concert.status == "confirmed", Concert.date >= clock.today())
    for concert in session.scalars(query).all():
        make_way(session, concert)


class ItemIn(BaseModel):
    student_id: str
    teacher_id: str
    piece: str = Field(min_length=1, max_length=200)


class ConcertIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    date: Day
    start: TimeOfDay
    minutes: int = Field(default=120, ge=30, le=360)
    room_id: str
    program: list[ItemIn] = []


def concert_out(session: Session, concert: Concert) -> dict[str, Any]:
    room = found(session, Room, concert.room_id)
    program = []
    for item in items_of(session, concert.id):
        student = found(session, Student, item.student_id)
        program.append({
            "student_id": item.student_id, "student": student_name(student),
            "photo_consent": student.photo_consent, "teacher_id": item.teacher_id,
            "teacher": found(session, Teacher, item.teacher_id).name, "piece": item.piece,
        })
    return {
        "id": concert.id, "title": concert.title, "date": str(concert.date),
        "start": text(concert.start), "end": text(concert.start + concert.minutes),
        "minutes": concert.minutes, "room_id": room.id, "room": room.name,
        "building": found(session, Building, room.building_id).name,
        "status": concert.status, "program": program,
    }


def save(session: Session, concert: Concert, body: ConcertIn) -> Concert:
    if moment(body.date, body.start) <= clock.now():
        raise fail("in_the_past")
    found(session, Room, body.room_id)
    for held in timetable.HELD_ROOMS:
        held(session, body.date, body.start, body.start + body.minutes, body.room_id)
    query = select(Concert).where(Concert.date == body.date, Concert.room_id == body.room_id)
    for other in session.scalars(query):
        if other.id != concert.id and overlaps(other, body.start, body.start + body.minutes):
            raise fail("room_busy")
    for key, value in body.model_dump(exclude={"program"}).items():
        setattr(concert, key, value)
    concert.start = body.start
    session.add(concert)
    session.flush()
    session.execute(delete(ConcertItem).where(ConcertItem.concert_id == concert.id))
    for position, item in enumerate(body.program):
        found(session, Student, item.student_id)
        found(session, Teacher, item.teacher_id)
        session.add(ConcertItem(concert_id=concert.id, position=position, **item.model_dump()))
    session.flush()
    if concert.status == "confirmed":
        make_way(session, concert)
    return concert


@router.get("/concerts", dependencies=[Depends(office)])
def concerts(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(Concert).order_by(Concert.date.desc())
    return [concert_out(session, c) for c in session.scalars(query)]


@router.post("/concerts", status_code=201, dependencies=[Depends(office)])
def plan(body: ConcertIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    concert = save(session, Concert(status="draft"), body)
    session.commit()
    return concert_out(session, concert)


def coming(session: Session, concert_id: str) -> Concert:
    concert = found(session, Concert, concert_id)
    if concert.date < clock.today():
        raise fail("in_the_past")
    return concert


@router.put("/concerts/{concert_id}", dependencies=[Depends(office)])
def change(
    concert_id: str, body: ConcertIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    concert = save(session, coming(session, concert_id), body)
    session.commit()
    return concert_out(session, concert)


@router.get("/concerts/{concert_id}/clashes", dependencies=[Depends(office)])
def clashes(concert_id: str, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    """What confirming would cancel."""
    return [
        {"id": x.id, "date": str(x.date), "start": text(x.start),
         "teacher": found(session, Teacher, x.teacher_id).name,
         "room": found(session, Room, x.room_id).name}
        for x in clashing(session, coming(session, concert_id))
    ]


@router.post("/concerts/{concert_id}/confirm", dependencies=[Depends(office)])
def confirm(concert_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    concert = coming(session, concert_id)
    concert.status = "confirmed"
    cancelled = make_way(session, concert)
    session.commit()
    return {**concert_out(session, concert), "cancelled": cancelled}


@router.delete("/concerts/{concert_id}", status_code=204, dependencies=[Depends(office)])
def call_off(concert_id: str, session: Session = Depends(get_session)) -> None:
    """Cancelled lessons stay cancelled: the office restores the ones it wants back."""
    concert = coming(session, concert_id)
    session.execute(delete(ConcertItem).where(ConcertItem.concert_id == concert.id))
    session.delete(concert)
    session.commit()


@router.get("/my/concerts")
def my_concerts(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    family = families.own_family(session, principal)
    mine = {s.id for s in families.students_of(session, family.id)}
    query = select(Concert).where(Concert.status == "confirmed", Concert.date >= clock.today())
    result = []
    for concert in session.scalars(query.order_by(Concert.date)):
        full = concert_out(session, concert)
        parts = [
            {"student": p["student"], "piece": p["piece"], "teacher": p["teacher"]}
            for p in full["program"] if p["student_id"] in mine
        ]
        if parts:
            keys = ("title", "date", "start", "end", "room", "building")
            result.append({**{k: full[k] for k in keys}, "parts": parts})
    return result
