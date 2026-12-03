"""Re-enrolment: the office opens it and sees it; the parent confirms or declines."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.auth import Principal
from songthrush_common.db import SessionDep

from . import reenrolment, timetable
from .api import Office, _found
from .family_api import _family, parent
from .models import Confirmation, Enrolment, Family, ReenrolmentRound, Student, Term

router = APIRouter()


class RoundBody(BaseModel):
    deadline: date


def _confirmations(session: Session, *where):
    return session.execute(
        select(Confirmation, Family)
        .join(Term, Term.id == Confirmation.term_id)
        .join(Enrolment, Enrolment.id == Confirmation.enrolment_id)
        .join(Student, Student.id == Enrolment.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(*where)
        .order_by(Term.starts_on, Student.name, Confirmation.id)
    ).all()


# --- the family --------------------------------------------------------------------------


@router.get("/family/reenrolments")
def my_reenrolments(session: SessionDep, principal: Principal = Depends(parent)):
    family = _family(session, principal)
    rows = _confirmations(session, Family.id == family.id, Term.ends_on >= clock.today())
    return [reenrolment.row(session, confirmation) for confirmation, _ in rows]


def _answer(session: Session, principal: Principal, enrolment_id: uuid.UUID, action) -> dict:
    timetable.lock(session)  # before the family is read: it may be leaving
    family = _family(session, principal)
    confirmation = reenrolment.find(session, enrolment_id, family.id)
    action(session, confirmation)
    return reenrolment.row(session, confirmation)


@router.post("/family/reenrolments/{enrolment_id}/confirm")
def confirm_mine(
    enrolment_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)
):
    return _answer(session, principal, enrolment_id, reenrolment.confirm)


@router.post("/family/reenrolments/{enrolment_id}/decline")
def decline_mine(
    enrolment_id: uuid.UUID, session: SessionDep, principal: Principal = Depends(parent)
):
    return _answer(session, principal, enrolment_id, reenrolment.decline)


# --- the office --------------------------------------------------------------------------


def _round(session: Session, term: Term) -> dict:
    current = session.get(ReenrolmentRound, term.id)
    return {
        "term_id": str(term.id),
        "deadline": current.deadline if current else None,
        "notified_at": current.notified_at if current else None,
        "rows": [
            {
                **reenrolment.row(session, confirmation),
                "family_id": str(family.id),
                "family_name": family.name,
                "problem": reenrolment.problem(session, confirmation),
            }
            for confirmation, family in _confirmations(session, Confirmation.term_id == term.id)
        ],
    }


@router.get("/reenrolments/{term_id}", dependencies=Office)
def get_round(term_id: uuid.UUID, session: SessionDep):
    timetable.lock(session)  # checking a held place is a placement check
    return _round(session, _found(session, Term, term_id, "term_not_found"))


@router.put("/reenrolments/{term_id}", dependencies=Office)
def open_round(term_id: uuid.UUID, body: RoundBody, session: SessionDep):
    timetable.lock(session)
    term = _found(session, Term, term_id, "term_not_found")
    reenrolment.open_round(session, term, body.deadline)
    return _round(session, term)


@router.post("/reenrolments/{term_id}/notify", dependencies=Office)
def notify_families(term_id: uuid.UUID, session: SessionDep):
    """One email to each family with a place to confirm, naming the date."""
    timetable.lock(session)
    term = _found(session, Term, term_id, "term_not_found")
    return {"families": reenrolment.notify(session, term)}


def _decide(session: Session, enrolment_id: uuid.UUID, action) -> dict:
    confirmation = reenrolment.find(session, enrolment_id)
    action(session, confirmation)
    return reenrolment.row(session, confirmation)


@router.post("/reenrolments/{enrolment_id}/confirm", dependencies=Office)
def confirm_for_parent(enrolment_id: uuid.UUID, session: SessionDep):
    return _decide(session, enrolment_id, reenrolment.confirm)


@router.post("/reenrolments/{enrolment_id}/decline", dependencies=Office)
def decline_for_parent(enrolment_id: uuid.UUID, session: SessionDep):
    return _decide(session, enrolment_id, reenrolment.decline)
