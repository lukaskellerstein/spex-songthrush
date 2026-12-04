"""The school's own instruments and their rentals."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from billing import handlers
from billing.models import Charge, Family, Instrument, Rental, Term
from common import clock
from common.auth import require
from common.service import get_session
from common.web import fail, found, row

router = APIRouter()
office = require("director", "office")

RENT = 900  # CZK for a term
DEPOSIT = 2000  # CZK, once


class InstrumentIn(BaseModel):
    number: str = Field(min_length=1, max_length=20)
    kind: Literal["violin", "cello", "flute", "guitar"]
    size: str = ""
    condition: str = ""
    in_repair: bool = False


def open_rental(session: Session, instrument_id: str) -> Rental | None:
    return session.scalar(
        select(Rental).where(
            Rental.instrument_id == instrument_id, Rental.returned_on.is_(None),
            Rental.renewed.is_(False),
        )
    )


def student_of(session: Session, student_id: str) -> tuple[Family, str]:
    for family in session.scalars(select(Family)):
        for student in family.students:
            if student["id"] == student_id:
                return family, student["name"]
    raise fail("not_found", 404)


def instrument_out(session: Session, item: Instrument) -> dict[str, Any]:
    rental = open_rental(session, item.id)
    return {**row(item), "rental": rental_out(session, rental) if rental else None}


def rental_out(session: Session, rental: Rental) -> dict[str, Any]:
    try:
        name = student_of(session, rental.student_id)[1]
    except Exception:  # the family's data was deleted
        name = ""
    instrument = found(session, Instrument, rental.instrument_id)
    first = deposit_rental(session, rental)
    return {
        **row(rental),
        "student": name,
        "number": instrument.number,
        "kind": instrument.kind,
        "deposit_returned_on": first.deposit_returned_on,
    }


@router.get("/instruments", dependencies=[Depends(office)])
def instruments(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(Instrument).order_by(Instrument.kind, Instrument.number)
    return [instrument_out(session, i) for i in session.scalars(query)]


def save(session: Session, item: Instrument, body: InstrumentIn) -> dict[str, Any]:
    clash = session.scalar(select(Instrument).where(Instrument.number == body.number))
    if clash and clash.id != item.id:
        raise fail("number_taken")
    for name, value in body.model_dump().items():
        setattr(item, name, value)
    session.add(item)
    session.commit()
    return instrument_out(session, item)


@router.post("/instruments", status_code=201, dependencies=[Depends(office)])
def add(body: InstrumentIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    return save(session, Instrument(), body)


@router.put("/instruments/{instrument_id}", dependencies=[Depends(office)])
def change(
    instrument_id: str, body: InstrumentIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    return save(session, found(session, Instrument, instrument_id), body)


@router.get("/students", dependencies=[Depends(office)])
def students(session: Session = Depends(get_session)) -> list[dict[str, str]]:
    return sorted(
        (
            {"id": s["id"], "name": s["name"]}
            for f in session.scalars(select(Family))
            for s in f.students
        ),
        key=lambda s: s["name"],
    )


@router.get("/terms", dependencies=[Depends(office)])
def terms(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [row(t) for t in session.scalars(select(Term).order_by(Term.start))]


class RentIn(BaseModel):
    instrument_id: str
    student_id: str
    term_id: str
    start_date: date | None = None


def charge(session: Session, rental: Rental, kind: str, amount: int, number: str) -> None:
    session.add(Charge(
        family_id=rental.family_id, term_id=rental.term_id, kind=kind, amount=amount,
        student_name=student_of(session, rental.student_id)[1], instrument_number=number,
    ))
    session.flush()


def start_rental(session: Session, body: RentIn) -> Rental:
    instrument = found(session, Instrument, body.instrument_id)
    term = found(session, Term, body.term_id)
    if instrument.in_repair:
        raise fail("in_repair")
    if open_rental(session, instrument.id):
        raise fail("already_rented")
    family, _ = student_of(session, body.student_id)
    rental = Rental(
        instrument_id=instrument.id, student_id=body.student_id, family_id=family.id,
        term_id=term.id, start_date=body.start_date or max(term.start, clock.today()),
    )
    session.add(rental)
    session.flush()
    charge(session, rental, "rent", RENT, instrument.number)
    charge(session, rental, "deposit", DEPOSIT, instrument.number)
    for hook in handlers.ON_NEW_CHARGE:
        hook(session, family.id, term.id)
    return rental


@router.get("/rentals", dependencies=[Depends(office)])
def rentals(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(Rental).where(Rental.renewed.is_(False)).order_by(Rental.start_date.desc())
    return [rental_out(session, r) for r in session.scalars(query)]


@router.post("/rentals", status_code=201, dependencies=[Depends(office)])
def rent(body: RentIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    rental = start_rental(session, body)
    session.commit()
    return rental_out(session, rental)


class RenewIn(BaseModel):
    term_id: str


@router.post("/rentals/{rental_id}/renew", status_code=201, dependencies=[Depends(office)])
def renew(
    rental_id: str, body: RenewIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Kept for the next term: rent again, no second deposit."""
    old = found(session, Rental, rental_id)
    term = found(session, Term, body.term_id)
    if old.returned_on or old.renewed:
        raise fail("wrong_state")
    if term.start <= found(session, Term, old.term_id).start:
        raise fail("terms_out_of_order")
    old.renewed = True
    new = Rental(
        instrument_id=old.instrument_id, student_id=old.student_id, family_id=old.family_id,
        term_id=term.id, start_date=term.start, renewed_from_id=old.id,
    )
    session.add(new)
    session.flush()
    charge(session, new, "rent", RENT, found(session, Instrument, old.instrument_id).number)
    for hook in handlers.ON_NEW_CHARGE:
        hook(session, new.family_id, term.id)
    session.commit()
    return rental_out(session, new)


class ReturnIn(BaseModel):
    good: bool
    note: str = ""
    in_repair: bool = False


@router.post("/rentals/{rental_id}/return", dependencies=[Depends(office)])
def give_back(
    rental_id: str, body: ReturnIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    rental = found(session, Rental, rental_id)
    if rental.returned_on or rental.renewed:
        raise fail("wrong_state")
    rental.returned_on, rental.return_good = clock.today(), body.good
    rental.return_note = body.note
    instrument = found(session, Instrument, rental.instrument_id)
    instrument.condition = body.note or ("v pořádku" if body.good else "poškozený")
    instrument.in_repair = body.in_repair
    session.commit()
    return rental_out(session, rental)


def deposit_rental(session: Session, rental: Rental) -> Rental:
    """The first rental of the chain: the one the deposit was paid with."""
    while rental.renewed_from_id:
        rental = found(session, Rental, rental.renewed_from_id)
    return rental


@router.post("/rentals/{rental_id}/deposit-returned", dependencies=[Depends(office)])
def deposit_returned(
    rental_id: str, session: Session = Depends(get_session)
) -> dict[str, Any]:
    rental = found(session, Rental, rental_id)
    if not rental.returned_on or not rental.return_good:
        raise fail("not_returned_in_good_condition")
    first = deposit_rental(session, rental)
    if first.deposit_returned_on:
        raise fail("deposit_already_returned")
    first.deposit_returned_on = clock.today()
    session.commit()
    return rental_out(session, rental)
