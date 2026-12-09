"""The family discount of each term: the office reads it, the director sets it (004, FR-012)."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db.models import FamilyDiscount, TermCopy, shared
from app.domain import discounts
from common.api import Tx, row
from common.auth import Identity, require
from common.web import conflict

router = APIRouter()
office = require("office", "director")
director = require("director")


class DiscountIn(BaseModel):
    school_year_id: uuid.UUID
    term_number: int = Field(ge=1, le=2)
    percent: int = Field(ge=0, le=100)
    covers_rent: bool


def shown(session: Tx, found: FamilyDiscount) -> dict[str, Any]:
    return row(found) | {
        "locked": discounts.locked(session, found.school_year_id, found.term_number)
    }


@router.get("/family-discounts")
def family_discounts(session: Tx, _: Identity = Depends(office)) -> list[dict[str, Any]]:
    query = select(FamilyDiscount).order_by(
        FamilyDiscount.school_year_id, FamilyDiscount.term_number
    )
    return [shown(session, found) for found in session.scalars(query)]


@router.put("/family-discounts")
def set_family_discount(
    body: DiscountIn, session: Tx, identity: Identity = Depends(director)
) -> dict[str, Any]:
    """Only a term that has no invoice yet; a sent invoice never changes."""
    known = session.scalar(
        select(TermCopy.id).where(
            TermCopy.school_year_id == body.school_year_id, TermCopy.number == body.term_number
        )
    )
    if known is None:
        raise conflict("unknown_term")
    if discounts.locked(session, body.school_year_id, body.term_number):
        raise conflict("discount_term_invoiced")
    found = session.scalar(
        select(FamilyDiscount).where(
            FamilyDiscount.school_year_id == body.school_year_id,
            FamilyDiscount.term_number == body.term_number,
        )
    )
    before = {"percent": found.percent, "covers_rent": found.covers_rent} if found else None
    if found is None:
        found = FamilyDiscount(**body.model_dump())
        session.add(found)
    found.percent, found.covers_rent = body.percent, body.covers_rent
    session.flush()
    shared.record(
        session,
        identity.account_id,
        "family_discount",
        found.id,
        before,
        {"percent": body.percent, "covers_rent": body.covers_rent},
    )
    return shown(session, found)
