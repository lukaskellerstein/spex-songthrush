"""Download of everything kept about a family, leaving, and the erasure list."""

import json
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.families import describe
from app.db import continuation, publish, timetable
from app.db.models import (
    Application,
    Concert,
    ConcertItem,
    Course,
    Enrolment,
    Family,
    Lesson,
    Participant,
    Student,
    SummerBooking,
    SummerCourse,
    Term,
)
from app.jobs import erasure
from common import clock
from common.api import Tx, get_or_404, row
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter()
office = require("office")


class LeaveIn(BaseModel):
    left_on: date


class ConsentIn(BaseModel):
    consent: bool


def own_data(session: Session, family_id: uuid.UUID) -> dict[str, Any]:
    family = get_or_404(session, Family, family_id)
    students = session.scalars(select(Student).where(Student.family_id == family_id)).all()
    ids = [s.id for s in students]
    enrolments = session.execute(
        select(Enrolment, Course.name_cs, Term.first_day)
        .join(Course, Course.id == Enrolment.course_id)
        .join(Term, Term.id == Enrolment.term_id)
        .where(Enrolment.student_id.in_(ids))
    )
    lessons = session.execute(
        select(Participant, Lesson, Student.name)
        .join(Lesson, Lesson.id == Participant.lesson_id)
        .join(Student, Student.id == Participant.student_id)
        .where(Participant.student_id.in_(ids))
        .order_by(Lesson.starts_at)
    )
    applications = session.scalars(select(Application).where(Application.family_id == family_id))
    program = session.execute(
        select(Concert.day, Student.name, ConcertItem.piece)
        .join(ConcertItem, ConcertItem.concert_id == Concert.id)
        .join(Student, Student.id == ConcertItem.student_id)
        .where(ConcertItem.student_id.in_(ids))
        .order_by(Concert.day)
    )
    summer = session.execute(
        select(SummerBooking, SummerCourse, Student.name)
        .join(SummerCourse, SummerCourse.id == SummerBooking.course_id)
        .join(Student, Student.id == SummerBooking.student_id)
        .where(SummerBooking.family_id == family_id)
        .order_by(SummerCourse.first_day)
    )
    return {
        "summer": [
            {
                "student": name,
                "course": c.name_cs,
                "first_day": c.first_day,
                "state": b.state,
                "amount": b.amount,
                "paid_at": b.paid_at,
            }
            for b, c, name in summer
        ],
        "family": describe(session, family),
        "applications": [row(a) for a in applications],
        "concerts": [{"day": d, "student": name, "piece": piece} for d, name, piece in program],
        "enrolments": [
            {
                "student_id": e.student_id,
                "course": course,
                "term_from": first,
                "state": e.state,
                "starts_on": e.starts_on,
                "ends_on": e.ends_on,
            }
            for e, course, first in enrolments
        ],
        "lessons": [
            {
                "student": name,
                "day": x.day,
                "start": x.start,
                "state": x.state,
                "mark": p.mark,
                "note": p.note,
            }
            for p, x, name in lessons
        ],
    }


@router.get("/my/export")
def export(
    request: Request, session: Tx, identity: Identity = Depends(require("parent"))
) -> Response:
    """All four services, or nothing: a request that is not answered fails the whole."""
    family_id = uuid.UUID(identity.family_id)
    data = {"school": own_data(session, family_id)}
    for service in ("identity", "billing", "messages"):
        data[service] = request.app.state.bus.request(
            service, "export_family", {"family_id": str(family_id)}
        )
    return Response(
        json.dumps(data, default=str, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="songthrush.json"'},
    )


@router.put("/students/{ident}/photo-consent")
def photo_consent(
    ident: uuid.UUID,
    body: ConsentIn,
    session: Tx,
    identity: Identity = Depends(require("office", "parent")),
) -> dict[str, Any]:
    student = get_or_404(session, Student, ident)
    if identity.role == "parent" and str(student.family_id) != identity.family_id:
        raise not_found()
    student.photo_consent = body.consent
    session.flush()
    return row(student)


@router.post("/families/{ident}/leave")
def leave(
    ident: uuid.UUID, body: LeaveIn, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    timetable.lock(session)
    family = get_or_404(session, Family, ident)
    if family.erased_at:
        raise not_found()
    if body.left_on > clock.today():
        raise conflict("left_in_the_future")
    query = (
        select(Enrolment)
        .join(Student, Student.id == Enrolment.student_id)
        .where(Student.family_id == ident, Enrolment.state.in_(timetable.HOLDING))
    )
    for enrolment in session.scalars(query).all():
        continuation.leave(session, enrolment)
    family.left_on = body.left_on
    publish.family_changed(session, family)
    return describe(session, family)


@router.get("/erasure/held", dependencies=[Depends(office)])
def held(request: Request, session: Tx) -> list[dict[str, Any]]:
    """Families past their year that are kept because money is owed one way or the other."""
    found = []
    for family in erasure.due_families(session):
        balance = request.app.state.bus.request(
            "billing", "family_balance", {"family_id": str(family.id)}
        )
        if erasure.money_owed(balance):
            found.append(describe(session, family) | balance)
    return found
