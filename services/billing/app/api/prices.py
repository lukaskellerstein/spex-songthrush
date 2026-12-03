"""Prices, pay rates and the school's details: the director writes, the office reads (FR-009)."""

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.db.models import (
    CourseCopy,
    MonthClose,
    PayRate,
    Price,
    SchoolDetails,
    TeacherCopy,
    TermCopy,
    shared,
)
from common.api import Name, Tx, row
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter()
office = require("office")
director = require("director")


class PriceIn(BaseModel):
    school_year_id: uuid.UUID
    course_id: uuid.UUID
    amount: int = Field(ge=0, le=1_000_000)


class PayRateIn(BaseModel):
    teacher_id: uuid.UUID
    kind: Literal["individual", "group"]
    per_hour: int = Field(ge=0, le=100_000)
    valid_from: date


class DetailsIn(BaseModel):
    name: Name
    address: Name
    company_id: Name
    bank_account: Name


@router.get("/catalog")
def catalog(session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    return {
        "teachers": [
            row(t) for t in session.scalars(select(TeacherCopy).order_by(TeacherCopy.name))
        ],
        "courses": [
            row(c) for c in session.scalars(select(CourseCopy).order_by(CourseCopy.name_cs))
        ],
        "terms": [row(t) for t in session.scalars(select(TermCopy).order_by(TermCopy.first_day))],
    }


@router.get("/prices")
def prices(session: Tx, _: Identity = Depends(office)) -> list[dict[str, Any]]:
    return [row(p) for p in session.scalars(select(Price))]


@router.put("/prices")
def set_price(body: PriceIn, session: Tx, identity: Identity = Depends(director)) -> dict[str, Any]:
    """Sent invoices keep their own amounts; this only affects later ones."""
    if session.get(CourseCopy, body.course_id) is None:
        raise not_found()
    price = session.scalar(
        select(Price).where(
            Price.school_year_id == body.school_year_id, Price.course_id == body.course_id
        )
    )
    before = price.amount if price else None
    if price is None:
        price = Price(**body.model_dump())
        session.add(price)
    price.amount = body.amount
    session.flush()
    shared.record(
        session, identity.account_id, "price", price.id, {"amount": before}, {"amount": body.amount}
    )
    return row(price)


@router.get("/pay-rates")
def pay_rates(session: Tx, _: Identity = Depends(office)) -> list[dict[str, Any]]:
    query = select(PayRate).order_by(PayRate.teacher_id, PayRate.kind, PayRate.valid_from)
    return [row(r) for r in session.scalars(query)]


@router.post("/pay-rates", status_code=201)
def add_pay_rate(
    body: PayRateIn, session: Tx, identity: Identity = Depends(director)
) -> dict[str, Any]:
    if session.get(TeacherCopy, body.teacher_id) is None:
        raise not_found()
    existing = session.scalar(
        select(PayRate).where(
            PayRate.teacher_id == body.teacher_id,
            PayRate.kind == body.kind,
            PayRate.valid_from == body.valid_from,
        )
    )
    if existing:
        raise conflict("rate_exists")
    # A rate cannot reach back into a month already paid.
    latest = session.scalar(select(func.max(MonthClose.month)))
    if latest and body.valid_from.strftime("%Y-%m") <= latest:
        raise conflict("month_already_closed")
    rate = PayRate(**body.model_dump())
    session.add(rate)
    session.flush()
    shared.record(
        session,
        identity.account_id,
        "pay_rate",
        rate.id,
        None,
        {"per_hour": rate.per_hour, "valid_from": rate.valid_from.isoformat()},
    )
    return row(rate)


@router.get("/school-details")
def details(session: Tx, _: Identity = Depends(office)) -> dict[str, Any] | None:
    found = session.get(SchoolDetails, 1)
    return row(found) if found else None


@router.put("/school-details")
def set_details(body: DetailsIn, session: Tx, _: Identity = Depends(director)) -> dict[str, Any]:
    found = session.merge(SchoolDetails(id=1, **body.model_dump()))
    session.flush()
    return row(found)
