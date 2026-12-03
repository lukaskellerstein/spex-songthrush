"""Instruments, rentals, deposits and rental prices; "office" includes the director,
and only the director sets the prices."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints, model_validator

from songthrush_common.auth import require
from songthrush_common.db import SessionDep

from . import instruments
from .api import Note

router = APIRouter(dependencies=[Depends(require("office"))])

Director = [Depends(require("director"))]
Number = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Price = Annotated[int, Field(ge=1, le=1_000_000)]


class InstrumentBody(BaseModel):
    number: Number
    kind: Literal["violin", "cello", "flute", "guitar"]
    size: Literal["1/4", "1/2", "3/4", "4/4"] | None = None
    condition: Note

    @model_validator(mode="after")
    def size_for_violins(self):
        if (self.kind == "violin") != (self.size is not None):
            raise ValueError("a violin has a size, nothing else does")
        return self


class EditBody(InstrumentBody):
    state: Literal["available", "repair"] | None = None


class RentBody(BaseModel):
    student_id: uuid.UUID
    term_id: uuid.UUID


class ReturnBody(BaseModel):
    good: bool
    condition: Note
    repair: bool
    returned_on: date | None = None  # today when not given


class DepositBody(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class PricesBody(BaseModel):
    rent: Price
    deposit: Price


@router.get("/instruments")
def stock(session: SessionDep):
    return instruments.stock(session)


@router.post("/instruments")
def record(body: InstrumentBody, session: SessionDep):
    return instruments.record(session, **body.model_dump())


@router.put("/instruments/{instrument_id}")
def edit(instrument_id: uuid.UUID, body: EditBody, session: SessionDep):
    return instruments.edit(session, instrument_id, **body.model_dump())


@router.get("/rentable")
def rentable(session: SessionDep):
    return instruments.rentable(session)


@router.post("/instruments/{instrument_id}/rent")
def rent(instrument_id: uuid.UUID, body: RentBody, session: SessionDep):
    return instruments.rent(session, instrument_id, body.student_id, body.term_id)


@router.get("/rentals")
def rentals(session: SessionDep):
    return instruments.rentals(session)


@router.delete("/rentals/{rental_id}", status_code=204)
def delete_rental(rental_id: uuid.UUID, session: SessionDep):
    instruments.delete(session, rental_id)


@router.post("/rentals/{rental_id}/return")
def take_back(rental_id: uuid.UUID, body: ReturnBody, session: SessionDep):
    return instruments.take_back(session, rental_id, **body.model_dump())


@router.post("/rentals/{rental_id}/deposit-repaid")
def deposit_repaid(rental_id: uuid.UUID, session: SessionDep, body: DepositBody | None = None):
    return instruments.repay_deposit(session, rental_id, (body.note or None) if body else None)


@router.get("/rental-prices")
def prices(session: SessionDep):
    return instruments.prices(session)


@router.put("/rental-prices", dependencies=Director)
def set_prices(body: PricesBody, session: SessionDep):
    return instruments.set_prices(session, body.rent, body.deposit)
