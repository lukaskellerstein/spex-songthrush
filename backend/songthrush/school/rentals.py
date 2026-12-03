"""Instruments to rent: the school's own instruments, rentals and returns.

A rental starts with a term and goes on until the instrument is returned. Billing charges
the rent and the deposit; see billing_feed.py.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.common.fields import DEPOSIT_CZK
from songthrush.school import billing_feed, planning
from songthrush.school.models import Instrument, Rental, RentalInstrument, Student

router = APIRouter(prefix="/api/school", dependencies=[Depends(auth.require("office"))])

Condition = Literal["good", "damaged", "in_repair"]
Number = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Size = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class InstrumentData(BaseModel):
    number: Number
    instrument_id: int  # the kind: an instrument of the courses
    size: Size = ""  # of a violin, such as 3/4
    condition: Condition


class InstrumentView(InstrumentData):
    id: int
    kind: str
    rented_to: str | None


class NewRental(BaseModel):
    rental_instrument_id: int
    student_id: int
    year: int
    term: Literal[1, 2]


class RentalView(BaseModel):
    id: int
    rental_instrument_id: int
    number: str
    kind: str
    student_id: int
    student: str
    year: int
    term: int
    rented_on: date
    returned_on: date | None
    returned_condition: str | None
    keep: int | None
    reason: str


class Return(BaseModel):
    condition: Condition
    keep: int | None = Field(default=None, ge=0, le=DEPOSIT_CZK, strict=True)  # of the deposit
    reason: Reason | None = None

    @model_validator(mode="after")
    def keep_unless_good(self) -> "Return":
        given = (self.keep is not None, self.reason is not None)
        if given != ((False, False) if self.condition == "good" else (True, True)):
            raise ValueError("keep and reason go with a return that is not in good condition")
        return self


def _open_rental(db: Session, instrument_id: int) -> Rental | None:
    query = select(Rental).where(
        Rental.rental_instrument_id == instrument_id, Rental.returned_on.is_(None)
    )
    return db.scalar(query)


def _instrument_view(db: Session, row: RentalInstrument) -> InstrumentView:
    kind = db.get(Instrument, row.instrument_id)
    assert kind is not None
    rental = _open_rental(db, row.id)
    student = db.get(Student, rental.student_id) if rental else None
    keys = ("id", "number", "instrument_id", "size", "condition")
    values = {key: getattr(row, key) for key in keys}
    rented_to = student.name if student else None
    return InstrumentView.model_validate({**values, "kind": kind.name, "rented_to": rented_to})


def _rental_view(db: Session, rental: Rental) -> RentalView:
    row = db.get(RentalInstrument, rental.rental_instrument_id)
    student = db.get(Student, rental.student_id)
    assert row is not None and student is not None
    kind = db.get(Instrument, row.instrument_id)
    assert kind is not None
    keys = (
        *("id", "rental_instrument_id", "student_id", "year", "term"),
        *("rented_on", "returned_on", "returned_condition", "keep", "reason"),
    )
    return RentalView(
        **{key: getattr(rental, key) for key in keys},
        number=row.number,
        kind=kind.name,
        student=student.name,
    )


def _save(db: Session, row: RentalInstrument, body: InstrumentData) -> InstrumentView:
    if db.get(Instrument, body.instrument_id) is None:
        raise HTTPException(422, "invalid")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as error:
        raise HTTPException(409, "number_taken") from error
    return _instrument_view(db, row)


@router.get("/rental-instruments")
def list_instruments(db: Session = Depends(get_db)) -> list[InstrumentView]:
    query = select(RentalInstrument).order_by(RentalInstrument.number)
    return [_instrument_view(db, row) for row in db.scalars(query)]


@router.post("/rental-instruments", status_code=201)
def add_instrument(body: InstrumentData, db: Session = Depends(get_db)) -> InstrumentView:
    return _save(db, RentalInstrument(), body)


@router.put("/rental-instruments/{instrument_id}")
def change_instrument(
    instrument_id: int, body: InstrumentData, db: Session = Depends(get_db)
) -> InstrumentView:
    row = db.get(RentalInstrument, instrument_id)
    if row is None:
        raise HTTPException(404, "not_found")
    return _save(db, row, body)


@router.get("/rentals")
def list_rentals(db: Session = Depends(get_db)) -> list[RentalView]:
    return [_rental_view(db, r) for r in db.scalars(select(Rental).order_by(Rental.id))]


@router.post("/rentals", status_code=201)
def rent(body: NewRental, db: Session = Depends(get_db)) -> RentalView:
    # The lock keeps two people from renting the same instrument at once.
    row = db.scalar(
        select(RentalInstrument)
        .where(RentalInstrument.id == body.rental_instrument_id)
        .with_for_update()
    )
    student = db.get(Student, body.student_id)
    year = planning.lock_year(db, body.year)
    if row is None or student is None or year is None:
        raise HTTPException(422, "invalid")
    if planning.term_span(year, body.term)[1] < planning.today():
        raise HTTPException(422, "term_over")
    if row.condition == "in_repair":
        raise HTTPException(409, "in_repair")
    if _open_rental(db, row.id):
        raise HTTPException(409, "already_rented")
    rental = Rental(**body.model_dump(), rented_on=planning.today(), reason="")
    db.add(rental)
    db.flush()
    billing_feed.tell(db, {student.family_id})
    db.commit()
    return _rental_view(db, rental)


@router.post("/rentals/{rental_id}/return")
def give_back(rental_id: int, body: Return, db: Session = Depends(get_db)) -> RentalView:
    rental = db.scalar(select(Rental).where(Rental.id == rental_id).with_for_update())
    if rental is None:
        raise HTTPException(404, "not_found")
    if rental.returned_on is not None:
        raise HTTPException(409, "already_returned")
    rental.returned_on = planning.today()
    rental.returned_condition = body.condition
    rental.keep = body.keep
    rental.reason = body.reason or ""
    row = db.get(RentalInstrument, rental.rental_instrument_id)
    student = db.get(Student, rental.student_id)
    assert row is not None and student is not None
    row.condition = body.condition
    db.flush()
    billing_feed.tell(db, {student.family_id})
    db.commit()
    return _rental_view(db, rental)
