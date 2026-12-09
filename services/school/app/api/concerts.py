"""Planning concerts (FR-050)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import cancellations, concerts, timetable
from app.db.models import Concert, ConcertItem, Room, Student, Teacher
from app.domain.concerts import minutes
from common import clock
from common.api import Name, Tx, get_or_404, row
from common.auth import Identity, require
from common.web import ApiError, conflict

router = APIRouter(prefix="/concerts", dependencies=[Depends(require("office"))])


class ItemIn(BaseModel):
    student_id: uuid.UUID
    piece: Name
    teacher_id: uuid.UUID


class ConcertIn(BaseModel):
    day: date
    start: time
    end: time
    room_id: uuid.UUID | None = None  # the hall, unless said otherwise
    items: list[ItemIn] = Field(max_length=100)


class ConfirmIn(BaseModel):
    confirm: bool = False


def describe(session: Session, concert: Concert) -> dict[str, Any]:
    query = (
        select(ConcertItem, Student.name, Teacher.name)
        .join(Student, Student.id == ConcertItem.student_id)
        .join(Teacher, Teacher.id == ConcertItem.teacher_id)
        .where(ConcertItem.concert_id == concert.id)
        .order_by(ConcertItem.position)
    )
    return row(concert) | {
        "items": [
            {
                "student_id": item.student_id,
                "student": student,
                "piece": item.piece,
                "teacher_id": item.teacher_id,
                "teacher": teacher,
            }
            for item, student, teacher in session.execute(query)
        ]
    }


def _store(session: Session, concert: Concert, body: ConcertIn) -> None:
    if body.start >= body.end:
        raise ApiError(400, "invalid_input", fields=["end"])
    room = (
        session.get(Room, body.room_id)
        if body.room_id
        else session.scalar(select(Room).where(Room.is_hall).limit(1))
    )
    if room is None:
        raise conflict("no_hall")
    concert.day, concert.starts, concert.ends = body.day, body.start, body.end
    concert.room_id = room.id
    session.add(concert)
    session.flush()
    session.execute(delete(ConcertItem).where(ConcertItem.concert_id == concert.id))
    for position, item in enumerate(body.items, start=1):
        get_or_404(session, Student, item.student_id)
        get_or_404(session, Teacher, item.teacher_id)
        session.add(ConcertItem(concert_id=concert.id, position=position, **item.model_dump()))
    session.flush()


def _draft(session: Session, ident: uuid.UUID) -> Concert:
    concert = get_or_404(session, Concert, ident)
    if concert.state != "draft":
        raise conflict("concert_confirmed")
    return concert


@router.get("")
def listing(session: Tx) -> list[dict[str, Any]]:
    query = select(Concert).order_by(Concert.day.desc())
    return [describe(session, c) for c in session.scalars(query)]


@router.post("", status_code=201)
def add(body: ConcertIn, session: Tx) -> dict[str, Any]:
    concert = Concert(state="draft")
    _store(session, concert, body)
    return describe(session, concert)


@router.put("/{ident}")
def change(ident: uuid.UUID, body: ConcertIn, session: Tx) -> dict[str, Any]:
    concert = _draft(session, ident)
    _store(session, concert, body)
    return describe(session, concert)


@router.delete("/{ident}", status_code=204)
def remove(ident: uuid.UUID, session: Tx) -> None:
    session.delete(_draft(session, ident))


def _preview(session: Session, concert: Concert) -> list[dict[str, Any]]:
    return [cancellations.describe(session, x) for x in concerts.affected(session, concert)]


@router.post("/{ident}/preview")
def preview(ident: uuid.UUID, session: Tx) -> dict[str, Any]:
    return {"lessons": _preview(session, _draft(session, ident))}


@router.post("/{ident}/confirm")
def confirm(
    ident: uuid.UUID, body: ConfirmIn, session: Tx, identity: Identity = Depends(require("office"))
) -> dict[str, Any]:
    timetable.lock(session)
    concert = _draft(session, ident)
    if timetable.interval(concert.day, concert.starts, 0)[0] <= clock.now():
        raise conflict("in_the_past")
    length = minutes(concert.starts, concert.ends)
    for other in concerts.upcoming(session):
        if (
            other.day == concert.day
            and other.starts < concert.ends
            and concert.starts < other.ends
            and length
        ):
            raise conflict("concert_clash")
    if concerts.summer_mornings(session, concert):
        raise conflict("summer_course_then")
    lessons = concerts.affected(session, concert)
    if lessons and not body.confirm:
        raise conflict("lessons_affected", lessons=_preview(session, concert))
    concert.state = "confirmed"
    for offer in concerts.offers(session, concert):
        offer.state = "withdrawn"
    cancellations.cancel(session, lessons, "school", identity.account_id)
    return describe(session, concert)
