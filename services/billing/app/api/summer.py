"""Paying for a summer place, and what the office sees of the money."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.db.models import SummerPayment, SummerRefund
from app.domain import summer
from common.api import Name, Tx, get_or_404
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter(prefix="/summer")
office = require("office")
parent = require("parent")


class ByHandIn(BaseModel):
    note: Name


@router.post("/bookings/{booking_id}/card-payments", status_code=201)
def start(
    booking_id: uuid.UUID, request: Request, session: Tx, identity: Identity = Depends(parent)
) -> dict[str, Any]:
    family_id = uuid.UUID(identity.family_id)
    # The school knows whether the place is still held for this family, and its price.
    hold = request.app.state.bus.request(
        "school", "summer_hold", {"booking_id": str(booking_id), "family_id": str(family_id)}
    )
    payment, url = summer.start(
        session,
        request.app.state.cards,
        booking_id,
        family_id,
        hold,
        identity.language,
        f"{request.app.state.settings.public_url}/summer",
        identity.account_id,
    )
    return {"id": payment.id, "redirect_url": url}


@router.get("/card-payments/{ident}")
def status(
    ident: uuid.UUID, request: Request, session: Tx, identity: Identity = Depends(parent)
) -> dict[str, Any]:
    payment = get_or_404(session, SummerPayment, ident)
    if str(payment.family_id) != identity.family_id:
        raise not_found()
    summer.refresh(session, request.app.state.cards, payment, identity.account_id)
    refund = summer.refund_of(session, payment.id)
    return {
        "id": payment.id,
        "state": payment.state,
        "confirmed": payment.confirmed_at is not None,
        "refund_state": refund.state if refund else None,
    }


@router.get("/courses/{course_id}/money", dependencies=[Depends(office)])
def money(course_id: uuid.UUID, session: Tx) -> list[dict[str, Any]]:
    return summer.money(session, course_id)


@router.get("/attention", dependencies=[Depends(office)])
def attention(session: Tx) -> dict[str, list[dict[str, Any]]]:
    return summer.attention(session)


@router.post("/refunds/{ident}/retry")
def retry(ident: uuid.UUID, session: Tx, identity: Identity = Depends(office)) -> dict[str, str]:
    refund = get_or_404(session, SummerRefund, ident)
    summer.retry(session, refund, identity.account_id)
    return {"state": refund.state}


@router.post("/refunds/{ident}/by-hand")
def by_hand(
    ident: uuid.UUID, body: ByHandIn, session: Tx, identity: Identity = Depends(office)
) -> dict[str, str]:
    refund = get_or_404(session, SummerRefund, ident)
    summer.repaid_by_hand(session, refund, body.note, identity.account_id)
    return {"state": refund.state}


@router.post("/payments/{ident}/refund")
def refund(ident: uuid.UUID, session: Tx, identity: Identity = Depends(office)) -> dict[str, str]:
    """Only for money with no place: places are given up or cancelled by their own rules."""
    payment = get_or_404(session, SummerPayment, ident)
    if payment.state != "succeeded" or payment.confirmed_at is not None:
        raise conflict("payment_has_a_place")
    found = summer.request_refund(session, payment, "office", identity.account_id)
    assert found
    return {"state": found.state}
