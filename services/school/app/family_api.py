"""The family area: a parent reads and changes only their own family (INV-4)."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends

from songthrush_common import clock
from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, lessons, reenrolment, timetable
from .forms import ChildBody, Contacts
from .models import Application, Enrolment, Family, Offer, Student, Term

router = APIRouter()

# Staff have their own endpoints; this one is for parents alone.
parent = require("parent")


def _family(session: SessionDep, principal: Principal, lock: bool = False) -> Family:
    family = (
        session.get(Family, principal.family_id, with_for_update=True if lock else None)
        if principal.family_id
        else None
    )
    if family is None or family.erased_at is not None:
        raise ApiError(404, "family_not_found", "No family for this account")
    return family


@router.get("/family")
def my_family(session: SessionDep, principal: Principal = Depends(parent)):
    return joining.family_detail(session, _family(session, principal))


@router.put("/family")
def change_contacts(body: Contacts, session: SessionDep, principal: Principal = Depends(parent)):
    timetable.lock(session)
    family = _family(session, principal, lock=True)
    joining.change_family(session, family, body.model_dump())
    lessons.sync_family(session, family.id)
    return joining.family_detail(session, family)


@router.put("/family/students/{student_id}")
def change_child(
    student_id: uuid.UUID,
    body: ChildBody,
    session: SessionDep,
    principal: Principal = Depends(parent),
):
    timetable.lock(session)  # before the row: lesson events carry the name
    family = _family(session, principal)
    student = session.get(Student, student_id, with_for_update=True)
    if student is None or student.family_id != family.id:
        raise ApiError(404, "student_not_found", "No such child in this family")
    for field, value in body.model_dump().items():
        setattr(student, field, value)
    session.flush()
    lessons.sync_family(session, family.id)
    return joining.student_row(student)


def _own_open_offer(session: SessionDep, principal: Principal, offer_id: uuid.UUID):
    family = _family(session, principal)
    timetable.lock(session)
    offer = session.get(Offer, offer_id)
    application = session.get(Application, offer.application_id) if offer else None
    if application is None or joining.family_of(session, application).id != family.id:
        raise ApiError(404, "offer_not_found", "No such offer")
    if offer.status != "open":
        raise ApiError(409, "offer_closed", "The offer is no longer open")
    return offer, application


def _first_day(session: SessionDep, offer: Offer) -> date:
    """The offer's start date, or today if that has passed (tomorrow once today's lesson
    has begun); `no_lessons_left` if the term has no lesson from then."""
    today = clock.today()
    start = max(offer.start_date, today)
    if (
        start == today
        and start.weekday() == offer.weekday
        and lesson_rules.has_started(start, offer.starts_at, clock.now())
    ):
        start += timedelta(days=1)
    term = session.get(Term, offer.term_id)
    if not timetable.weekly_dates(session, term, offer.weekday, start):
        raise ApiError(409, "no_lessons_left", "No lesson left in the term")
    return start


@router.post("/family/offers/{offer_id}/accept")
def accept_offer(offer_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)):
    """The offer has held the slot, so no clash is checked again; the lessons are made.
    An offer accepted late starts with the first lesson still to come."""
    offer, application = _own_open_offer(session, principal, offer_id)
    start = _first_day(session, offer)
    offer.status = "accepted"
    application.status = "accepted"
    enrolment = Enrolment(
        application_id=application.id,
        student_id=application.student_id,
        course_id=offer.course_id,
        term_id=offer.term_id,
        group_id=offer.group_id,
        teacher_id=offer.teacher_id,
        room_id=offer.room_id,
        weekday=offer.weekday,
        starts_at=offer.starts_at,
        minutes=offer.minutes,
        start_date=start,
        status="active",
    )
    session.add(enrolment)
    session.flush()
    lessons.sync(session, enrolment)
    reenrolment.on_enrolled(session, enrolment)
    return joining.application_rows(session, [application])[0]


@router.post("/family/offers/{offer_id}/decline")
def decline_offer(offer_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)):
    offer, application = _own_open_offer(session, principal, offer_id)
    offer.status = "declined"
    joining.close(session, application)
    return joining.application_rows(session, [application])[0]
