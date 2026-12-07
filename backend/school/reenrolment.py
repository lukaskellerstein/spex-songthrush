"""Before a new term, current students confirm that they go on."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.service import get_session
from common.web import fail, found, row
from school import families, joining, notify, timetable
from school.models import (
    Confirmation,
    Course,
    Family,
    Place,
    Round,
    Slot,
    Student,
    Teacher,
    Term,
)
from school.views import student_name

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")


class RoundIn(BaseModel):
    from_term_id: str
    term_id: str
    deadline: date


def same_time(session: Session, old: Slot, term: Term, made: dict[str, Slot]) -> Slot:
    """The same course, teacher, room and time in the new term."""
    if old.id in made:
        return made[old.id]
    course = found(session, Course, old.course_id)
    existing = session.scalar(
        select(Slot).where(
            Slot.term_id == term.id, Slot.course_id == old.course_id,
            Slot.teacher_id == old.teacher_id, Slot.room_id == old.room_id,
            Slot.weekday == old.weekday, Slot.start == old.start, Slot.minutes == old.minutes,
        )
    )
    # An individual time left empty has no lessons any more; it is made anew.
    if existing and (course.kind == "group" or timetable.slot_lessons(session, existing.id)):
        made[old.id] = existing
    else:
        made[old.id] = timetable.new_slot(
            session, term, course, old.teacher_id, old.room_id, old.weekday, old.start,
            old.minutes, term.start,
        )
    return made[old.id]


def open_round(session: Session, body: RoundIn) -> Round:
    old_term, term = found(session, Term, body.from_term_id), found(session, Term, body.term_id)
    if term.start <= old_term.end:
        raise fail("terms_out_of_order")
    if body.deadline < clock.today() or body.deadline >= term.start:
        raise fail("bad_deadline")
    if session.scalar(select(Round).where(Round.term_id == term.id)):
        raise fail("round_exists")
    item = Round(**body.model_dump())
    session.add(item)
    session.flush()
    made: dict[str, Slot] = {}
    current = session.execute(
        select(Place, Slot)
        .join(Slot, Slot.id == Place.slot_id)
        .where(Slot.term_id == old_term.id, Place.status == "active")
        .order_by(Slot.weekday, Slot.start, Place.id)
    ).all()
    for place, old_slot in current:
        confirmation = Confirmation(
            round_id=item.id, old_place_id=place.id, student_id=place.student_id,
            course_id=old_slot.course_id,
        )
        try:
            with session.begin_nested():
                slot = same_time(session, old_slot, term, made)
                held = timetable.join_slot(
                    session, slot, place.student_id, term.start, status="held"
                )
            confirmation.new_place_id = held.id
        except HTTPException:
            made.pop(old_slot.id, None)
            confirmation.answer = "conflict"
        session.add(confirmation)
        session.flush()
        student = found(session, Student, place.student_id)
        notify.family(
            session, student.family_id, "reenrolment",
            {"student": student_name(student), "deadline": str(body.deadline),
             "unpaid": found(session, Family, student.family_id).blocked},
        )
    return item


def confirmation_out(session: Session, item: Confirmation) -> dict[str, Any]:
    course = found(session, Course, item.course_id)
    student = found(session, Student, item.student_id)
    out = {
        **row(item),
        "student": student_name(student),
        "unpaid": found(session, Family, student.family_id).blocked,
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "time": None,
    }
    place_id = item.new_place_id or item.old_place_id
    place = session.get(Place, place_id)
    if place:
        slot = found(session, Slot, place.slot_id)
        out["time"] = {
            "weekday": slot.weekday,
            "start": f"{slot.start // 60:02d}:{slot.start % 60:02d}",
            "teacher": found(session, Teacher, slot.teacher_id).name,
        }
    return out


@router.post("/reenrolment", status_code=201, dependencies=[Depends(office)])
def start_round(body: RoundIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    item = open_round(session, body)
    session.commit()
    return row(item)


@router.get("/reenrolment", dependencies=[Depends(office)])
def rounds(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [
        {
            **row(item),
            "answers": [
                confirmation_out(session, c)
                for c in session.scalars(
                    select(Confirmation).where(Confirmation.round_id == item.id)
                )
            ],
        }
        for item in session.scalars(select(Round).order_by(Round.deadline.desc()))
    ]


@router.get("/my/reenrolment")
def mine(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    family = families.own_family(session, principal)
    students = [s.id for s in families.students_of(session, family.id)]
    query = (
        select(Confirmation, Round.deadline)
        .join(Round, Round.id == Confirmation.round_id)
        .where(Confirmation.student_id.in_(students), Confirmation.answer != "conflict")
        .order_by(Round.deadline.desc())
    )
    return [
        {**confirmation_out(session, c), "deadline": str(deadline)}
        for c, deadline in session.execute(query)
    ]


class GoOn(BaseModel):
    go_on: bool


def finish(session: Session, item: Confirmation, answer: str) -> None:
    place = session.get(Place, item.new_place_id) if item.new_place_id else None
    item.answer = answer
    if place is None or place.status != "held":
        return
    if answer == "yes":
        timetable.activate(session, place)
        return
    slot_id = place.slot_id
    item.new_place_id = None
    timetable.release_held(session, place)
    joining.note_freed(session, item.course_id, slot_id)


@router.post("/my/reenrolment/{confirmation_id}")
def answer(
    confirmation_id: str,
    body: GoOn,
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = found(session, Confirmation, confirmation_id)
    family = families.own_family(session, principal)
    if found(session, Student, item.student_id).family_id != family.id:
        raise fail("not_found", 404)
    if clock.today() > found(session, Round, item.round_id).deadline:
        raise fail("deadline_passed")
    if item.answer != "waiting":
        raise fail("wrong_state")
    if body.go_on and family.blocked:
        raise fail("unpaid_no_place")
    finish(session, item, "yes" if body.go_on else "no")
    session.commit()
    return confirmation_out(session, item)


def release_unanswered(session: Session) -> None:
    """Daily: after the deadline, the place goes to the waiting list."""
    query = (
        select(Confirmation)
        .join(Round, Round.id == Confirmation.round_id)
        .where(Round.deadline < clock.today(), Confirmation.answer == "waiting")
    )
    for item in session.scalars(query).all():
        finish(session, item, "expired")
