"""Instruments, rentals, returns and deposits."""

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Instrument, Rental, StudentCopy, shared
from app.domain import rentals
from common import clock
from common.api import Name, Text, Tx, get_or_404, row
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter()
office = require("office")


class InstrumentIn(BaseModel):
    number: Name
    type: Name
    size: Text = ""
    condition: Text = ""


class InstrumentChange(BaseModel):
    condition: Text | None = None
    state: Literal["available", "repair", "retired"] | None = None


class RentalIn(BaseModel):
    instrument_id: uuid.UUID
    student_id: uuid.UUID
    from_day: date


class ReturnIn(BaseModel):
    returned_on: date
    condition: Literal["good", "damaged"]


def describe(session: Session, rental: Rental) -> dict[str, Any]:
    instrument = session.get(Instrument, rental.instrument_id)
    student = session.get(StudentCopy, rental.student_id)
    assert instrument
    return row(rental) | {
        "number": instrument.number,
        "type": instrument.type,
        "student": student.name if student else "",
        "deposit_to_repay": rentals.deposit_to_repay(session, rental),
    }


@router.get("/instruments", dependencies=[Depends(office)])
def instruments(session: Tx) -> list[dict[str, Any]]:
    return [row(i) for i in session.scalars(select(Instrument).order_by(Instrument.number))]


@router.get("/students", dependencies=[Depends(office)])
def students(session: Tx) -> list[dict[str, Any]]:
    """Whom an instrument can be rented to."""
    return [
        {"id": s.id, "name": s.name}
        for s in session.scalars(select(StudentCopy).order_by(StudentCopy.name))
    ]


@router.post("/instruments", status_code=201, dependencies=[Depends(office)])
def add(body: InstrumentIn, session: Tx) -> dict[str, Any]:
    if session.scalar(select(Instrument.id).where(Instrument.number == body.number)):
        raise conflict("number_taken")
    instrument = Instrument(**body.model_dump())
    session.add(instrument)
    session.flush()
    return row(instrument)


@router.patch("/instruments/{ident}", dependencies=[Depends(office)])
def change(ident: uuid.UUID, body: InstrumentChange, session: Tx) -> dict[str, Any]:
    instrument = get_or_404(session, Instrument, ident)
    if body.condition is not None:
        instrument.condition = body.condition
    if body.state:
        if instrument.state == "rented":
            raise conflict("instrument_is_rented")
        instrument.state = body.state
    session.flush()
    return row(instrument)


@router.get("/rentals", dependencies=[Depends(office)])
def listing(session: Tx) -> list[dict[str, Any]]:
    query = select(Rental).order_by(Rental.returned_on.is_not(None), Rental.from_day.desc())
    return [describe(session, r) for r in session.scalars(query)]


@router.post("/rentals", status_code=201)
def rent(body: RentalIn, session: Tx, identity: Identity = Depends(office)) -> dict[str, Any]:
    instrument = session.get(Instrument, body.instrument_id, with_for_update=True)
    student = session.get(StudentCopy, body.student_id)
    if instrument is None or student is None:
        raise not_found()
    if instrument.state != "available":
        raise conflict("instrument_not_available")
    instrument.state = "rented"
    rental = Rental(**body.model_dump(), family_id=student.family_id)
    session.add(rental)
    session.flush()
    shared.record(session, identity.account_id, "rental", rental.id)
    return describe(session, rental)


@router.post("/rentals/{ident}/return")
def give_back(
    ident: uuid.UUID, body: ReturnIn, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    rental = session.get(Rental, ident, with_for_update=True)
    if rental is None:
        raise not_found()
    if rental.returned_on:
        raise conflict("already_returned")
    if not rental.from_day <= body.returned_on <= clock.today():
        raise conflict("bad_return_day")
    rental.returned_on, rental.return_condition = body.returned_on, body.condition
    instrument = session.get(Instrument, rental.instrument_id)
    assert instrument
    # A damaged one cannot be rented until the office says it is back from repair.
    instrument.state = "available" if body.condition == "good" else "repair"
    session.flush()
    shared.record(session, identity.account_id, "rental_return", rental.id)
    return describe(session, rental)


@router.post("/rentals/{ident}/deposit-repaid")
def deposit_repaid(
    ident: uuid.UUID, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    rental = session.get(Rental, ident, with_for_update=True)
    if rental is None:
        raise not_found()
    if not rentals.deposit_to_repay(session, rental):
        raise conflict("nothing_to_repay")
    rental.deposit_repaid_on = clock.today()
    session.flush()
    shared.record(session, identity.account_id, "deposit_repaid", rental.id)
    return describe(session, rental)
