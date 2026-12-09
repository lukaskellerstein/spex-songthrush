"""Paying by card, with the offline test provider (FR-031). The service believes only
the provider's status, never what the browser says on return."""

import uuid
from decimal import Decimal
from html import escape
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CardPayment, FakeCard, Invoice, SummerPayment
from app.domain import accounts, summer
from common import clock
from common.api import Tx, get_or_404
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter()
parent = require("parent")


def _own_invoice(session: Session, ident: uuid.UUID, identity: Identity) -> Invoice:
    invoice = get_or_404(session, Invoice, ident)
    if str(invoice.family_id) != identity.family_id:
        raise not_found()
    return invoice


def _refresh(request: Request, session: Session, payment: CardPayment, who: str) -> None:
    session.refresh(payment, with_for_update=True)
    if payment.state != "started":
        return
    payment.state = request.app.state.cards.status(session, payment.provider_ref)
    if payment.state == "succeeded":
        invoice = session.get(Invoice, payment.invoice_id, with_for_update=True)
        assert invoice
        accounts.pay(
            session, invoice, Decimal(payment.amount), "card", f"card:{payment.provider_ref}", who
        )


@router.post("/invoices/{ident}/card-payments", status_code=201)
def start(
    ident: uuid.UUID, request: Request, session: Tx, identity: Identity = Depends(parent)
) -> dict[str, Any]:
    invoice = _own_invoice(session, ident, identity)
    amount = int(accounts.owed(session, invoice).to_integral_value(rounding="ROUND_CEILING"))
    if amount <= 0:
        raise conflict("already_paid")
    ref, url = request.app.state.cards.start(
        session,
        invoice.number,
        amount,
        identity.language,
        f"{request.app.state.settings.public_url}/invoices",
    )
    payment = CardPayment(
        invoice_id=invoice.id,
        provider_ref=ref,
        amount=amount,
        state="started",
        created_at=clock.now(),
    )
    session.add(payment)
    session.flush()
    return {"id": payment.id, "redirect_url": url}


@router.get("/card-payments/{ident}")
def status(
    ident: uuid.UUID, request: Request, session: Tx, identity: Identity = Depends(parent)
) -> dict[str, Any]:
    payment = get_or_404(session, CardPayment, ident)
    _own_invoice(session, payment.invoice_id, identity)
    _refresh(request, session, payment, identity.account_id)
    return {"id": payment.id, "state": payment.state}


def _fake(
    session: Session, ref: str, identity: Identity
) -> tuple[FakeCard, CardPayment | SummerPayment]:
    """The pretend card and what it pays for: an invoice or a summer place, of this family."""
    card = session.get(FakeCard, ref)
    payment: CardPayment | SummerPayment | None = session.scalar(
        select(CardPayment).where(CardPayment.provider_ref == ref)
    ) or session.scalar(select(SummerPayment).where(SummerPayment.provider_ref == ref))
    if card is None or payment is None:
        raise not_found()
    if isinstance(payment, CardPayment):
        _own_invoice(session, payment.invoice_id, identity)
    elif str(payment.family_id) != identity.family_id:
        raise not_found()
    return card, payment


@router.get("/test-card/{ref}", response_class=HTMLResponse)
def test_page(ref: str, session: Tx, identity: Identity = Depends(parent)) -> HTMLResponse:
    card, payment = _fake(session, ref, identity)
    english = card.language == "en"
    warning = (
        "TEST PAYMENT. No money moves and no card details are asked."
        if english
        else "ZKUŠEBNÍ PLATBA. Žádné peníze se nepřevádějí a údaje o kartě nezadáváte."
    )
    actions = ["pay", "fail", "cancel"]
    labels = ["Pay", "Fail", "Cancel"] if english else ["Zaplatit", "Selhat", "Zrušit"]
    if isinstance(payment, SummerPayment):
        actions.append("pay-refund-fails")
        labels.append(
            "Pay, but a later refund fails" if english else "Zaplatit, ale vrácení peněz selže"
        )
    buttons = "".join(
        f'<form method="post" action="/api/billing/test-card/{escape(ref)}/{action}">'
        f"<button>{label}</button></form>"
        for action, label in zip(actions, labels, strict=True)
    )
    return HTMLResponse(
        f'<!doctype html><html lang="{card.language}"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Test</title><h1>{warning}</h1>"
        f"<p>{escape(card.reference)}: {card.amount} CZK</p>{buttons}"
    )


@router.post("/test-card/{ref}/{action}")
def test_answer(
    ref: str,
    action: Literal["pay", "fail", "cancel", "pay-refund-fails"],
    request: Request,
    session: Tx,
    identity: Identity = Depends(parent),
) -> RedirectResponse:
    card, payment = _fake(session, ref, identity)
    if card.state == "started":
        card.state = {"fail": "failed", "cancel": "cancelled"}.get(action, "succeeded")
        if card.state == "succeeded":
            card.paid_at = clock.now()
            card.refund_fails = action == "pay-refund-fails"
    session.flush()
    if isinstance(payment, CardPayment):
        _refresh(request, session, payment, identity.account_id)
    else:
        summer.refresh(session, request.app.state.cards, payment, identity.account_id)
    return RedirectResponse(card.return_url, status_code=303)
