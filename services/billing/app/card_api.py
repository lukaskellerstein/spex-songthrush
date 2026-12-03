"""The fake card provider's page and the callback it sends (AD-9).

All public: the page is reached by its payment's unguessable id, and the callback is
authorised by its signature (it is the only CSRF exemption, AD-4).
"""

import json
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, ValidationError

from songthrush_common.auth import public
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import card, card_page, invoicing
from .bank_api import raw_body

CALLBACK_PATH = "/card/callback"



def _cards_on(request: Request) -> None:
    """With no card provider there is no page and no callback."""
    if request.app.state.card is None:
        raise ApiError(404, "payment_not_found", "No card payments")


router = APIRouter(dependencies=[Depends(public), Depends(_cards_on)])


class CardBody(BaseModel):
    card_number: str = Field(max_length=40)


class Callback(BaseModel):
    payment_id: uuid.UUID
    status: Literal["succeeded", "declined"]
    amount: Decimal


@router.get("/fakecard/{payment_id}", response_class=HTMLResponse)
def page(payment_id: uuid.UUID, session: SessionDep):
    payment = card.found(session, payment_id)
    invoice = invoicing.found(session, payment.invoice_id)
    problem = None
    try:
        card.current(session, payment_id)
    except ApiError as error:
        problem = error.code
    return HTMLResponse(
        card_page.render(
            invoicing.language_of(session, invoice.family_id),
            number=invoice.number,
            amount=payment.amount,
            back_url=f"/family/invoices/{invoice.id}",
            problem=problem,
        ),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/fakecard/{payment_id}")
def submit(payment_id: uuid.UUID, body: CardBody, request: Request):
    # A session of its own, closed before the provider calls back.
    with request.app.state.db.session() as session:
        amount = card.current(session, payment_id).amount
    return {"status": request.app.state.card.charge(payment_id, amount, body.card_number)}


@router.post(CALLBACK_PATH)
def callback(request: Request, raw: Annotated[bytes, Depends(raw_body)], session: SessionDep):
    if not request.app.state.card.verify(raw, request.headers.get(card.SIGNATURE_HEADER)):
        raise ApiError(403, "bad_signature", "The signature does not match")
    try:
        body = Callback.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        raise ApiError(422, "invalid_request", "Not a callback", fields=["body"]) from None
    card.result(session, body.payment_id, body.status, body.amount)
    return {"status": "ok"}
