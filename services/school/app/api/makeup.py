"""Teachers offer free times; parents book and cancel (FR-023)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import holds, makeup, timetable
from app.db.models import (
    Course,
    Lesson,
    MakeupBooking,
    MakeupOffer,
    Participant,
    Student,
    Term,
    shared,
)
from app.domain import makeup as rights
from common import clock
from common.api import Tx, get_or_404
from common.auth import Identity, require
from common.web import ApiError, conflict, not_found

router = APIRouter()
staff = require("teacher", "office")
parent = require("parent")


class OfferIn(BaseModel):
    teacher_id: uuid.UUID | None = None  # the office says whose; a teacher offers their own
    room_id: uuid.UUID
    day: date
    start: time
    minutes: int = Field(ge=15, le=240)


class BookingIn(BaseModel):
    participant_id: uuid.UUID  # the missed lesson
    offer_id: uuid.UUID


@router.get("/makeup-offers")
def offers(session: Tx, identity: Identity = Depends(staff)) -> list[dict[str, Any]]:
    query = (
        select(MakeupOffer)
        .where(MakeupOffer.day >= clock.today(), MakeupOffer.state != "withdrawn")
        .order_by(MakeupOffer.day, MakeupOffer.start)
    )
    if identity.role == "teacher":
        query = query.where(MakeupOffer.teacher_id == uuid.UUID(identity.teacher_id))
    return [makeup.describe_offer(session, o) for o in session.scalars(query)]


@router.post("/makeup-offers", status_code=201)
def offer(body: OfferIn, session: Tx, identity: Identity = Depends(staff)) -> dict[str, Any]:
    teacher_id = uuid.UUID(identity.teacher_id) if identity.role == "teacher" else body.teacher_id
    if teacher_id is None:
        raise ApiError(400, "invalid_input", fields=["teacher_id"])
    term = session.scalar(select(Term).where(Term.first_day <= body.day, Term.last_day >= body.day))
    if term is None:
        raise conflict("outside_term")
    if timetable.interval(body.day, body.start, body.minutes)[0] <= clock.now():
        raise conflict("in_the_past")
    timetable.lock(session)
    slot = timetable.Slot(teacher_id, body.room_id, body.start)
    timetable.check(session, None, slot, [body.day], minutes=body.minutes)
    made = MakeupOffer(
        teacher_id=teacher_id,
        room_id=body.room_id,
        term_id=term.id,
        day=body.day,
        start=body.start,
        minutes=body.minutes,
    )
    session.add(made)
    session.flush()
    return makeup.describe_offer(session, made)


@router.post("/makeup-offers/{ident}/withdraw")
def withdraw(ident: uuid.UUID, session: Tx, identity: Identity = Depends(staff)) -> dict[str, Any]:
    timetable.lock(session)
    found = get_or_404(session, MakeupOffer, ident)
    if identity.role == "teacher" and str(found.teacher_id) != identity.teacher_id:
        raise not_found()
    if found.state != "free":
        # A booked time is cancelled as a lesson, which returns the child's right.
        raise conflict("offer_not_available")
    found.state = "withdrawn"
    return makeup.describe_offer(session, found)


def _own_student(session: Session, ident: uuid.UUID, identity: Identity) -> Student:
    student = get_or_404(session, Student, ident)
    if str(student.family_id) != identity.family_id:
        raise not_found()
    return student


@router.get("/my/makeup-rights")
def my_rights(session: Tx, identity: Identity = Depends(parent)) -> dict[str, Any]:
    family_id = uuid.UUID(identity.family_id)
    rights_found, booked = [], []
    students = session.scalars(select(Student).where(Student.family_id == family_id)).all()
    for student in students:
        used = makeup.bookings_of(session, student.id)
        for participant, lesson in makeup.missed_lessons(session, student.id):
            if rights.refusal(makeup.missed(participant, lesson), used):
                continue
            course = session.get(Course, lesson.course_id)
            assert course
            rights_found.append(
                {
                    "participant_id": participant.id,
                    "child": student.name,
                    "course_cs": course.name_cs,
                    "course_en": course.name_en,
                    "missed_day": lesson.day,
                    "missed_start": lesson.start,
                    "mark": participant.mark,
                    "offers": [
                        makeup.describe_offer(session, o)
                        for o in makeup.offers_for(session, lesson)
                    ],
                }
            )
        for booking, lesson in session.execute(
            select(MakeupBooking, Lesson)
            .join(Lesson, Lesson.id == MakeupBooking.lesson_id)
            .where(
                MakeupBooking.student_id == student.id,
                MakeupBooking.state == "booked",
                Lesson.starts_at > clock.now(),
            )
        ):
            booked.append(
                {"id": booking.id, "child": student.name, "day": lesson.day, "start": lesson.start}
            )
    return {
        "blocked": holds.is_blocked(session, family_id),
        "rights": rights_found,
        "booked": booked,
    }


@router.post("/makeup-bookings", status_code=201)
def book(body: BookingIn, session: Tx, identity: Identity = Depends(parent)) -> dict[str, Any]:
    participant = get_or_404(session, Participant, body.participant_id)
    _own_student(session, participant.student_id, identity)
    booking, lesson = makeup.book(session, participant, body.offer_id)
    return {"id": booking.id, "day": lesson.day, "start": lesson.start}


@router.post("/makeup-bookings/{ident}/cancel")
def cancel(ident: uuid.UUID, session: Tx, identity: Identity = Depends(parent)) -> dict[str, str]:
    booking = get_or_404(session, MakeupBooking, ident)
    _own_student(session, booking.student_id, identity)
    state = makeup.cancel_by_parent(session, booking)
    shared.record(session, identity.account_id, "makeup_cancel", booking.id, None, {"state": state})
    return {"state": state}
