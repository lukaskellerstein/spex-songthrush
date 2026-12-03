"""The family area: a parent reads and changes only their own family (INV-4)."""

import uuid

from fastapi import APIRouter, Depends

from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import joining, lessons, reenrolment, timetable
from .forms import ChildBody, Contacts
from .models import Application, Enrolment, Family, Offer, Student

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


@router.post("/family/offers/{offer_id}/accept")
def accept_offer(offer_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)):
    """The offer has held the slot, so nothing is checked again; the lessons are made."""
    offer, application = _own_open_offer(session, principal, offer_id)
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
        start_date=offer.start_date,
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
