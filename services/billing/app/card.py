"""Card payments behind one provider interface (AD-9). Only the fake provider exists."""

import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common.errors import ApiError

from . import invoicing, payments, rules
from .config import Settings
from .models import CardPayment

SIGNATURE_HEADER = "X-Card-Signature"
SUCCESS_CARD = "4242424242424242"
DECLINE_CARD = "4000000000000002"
_CARDS = {SUCCESS_CARD: "succeeded", DECLINE_CARD: "declined"}

Send = Callable[[str, bytes, dict], int]
"""(url, body, headers) -> HTTP status."""


class CardProvider(Protocol):
    def checkout_url(self, payment_id: uuid.UUID) -> str:
        """Where the parent goes to pay."""

    def verify(self, body: bytes, signature: str | None) -> bool:
        """Whether a callback really comes from the provider."""


def _post(url: str, body: bytes, headers: dict) -> int:
    try:
        # trust_env=False: the service calls itself, never through a proxy.
        return httpx.post(
            url, content=body, headers=headers, timeout=10, trust_env=False
        ).status_code
    except httpx.HTTPError:
        return 0


class FakeCardProvider:
    """Offline test mode: its page is served by billing, and two card numbers exist."""

    def __init__(self, settings: Settings, send: Send = _post) -> None:
        self.secret = settings.card_callback_secret
        self.callback_url = settings.card_callback_url
        self.send = send

    def checkout_url(self, payment_id: uuid.UUID) -> str:
        return f"/api/billing/fakecard/{payment_id}"

    def verify(self, body: bytes, signature: str | None) -> bool:
        return rules.signature_valid(self.secret, body, signature)

    def charge(self, payment_id: uuid.UUID, amount: Decimal, card_number: str) -> str:
        """What the provider does when its page is submitted: tells the school how it
        went with a signed callback. No database transaction may be open."""
        status = _CARDS.get("".join(card_number.split()))
        if status is None:
            raise ApiError(422, "card_number_unknown", "Not one of the test cards")
        body = json.dumps(
            {
                "payment_id": str(payment_id),
                "status": status,
                "amount": payments.amount_text(amount),
            }
        ).encode()
        headers = {
            "Content-Type": "application/json",
            SIGNATURE_HEADER: rules.signature(self.secret, body),
        }
        if self.send(self.callback_url, body, headers) != 200:
            raise ApiError(502, "card_callback_failed", "The payment could not be confirmed")
        return status


def make_provider(settings: Settings) -> FakeCardProvider | None:
    """None: no card payments."""
    if settings.card_provider not in ("fake", "none"):
        raise RuntimeError("CARD_PROVIDER: 'fake' or 'none'")
    return FakeCardProvider(settings) if settings.cards_offered else None


# --- the school's side -------------------------------------------------------------------


def start(session: Session, invoice_id: uuid.UUID, family_id: uuid.UUID | None) -> CardPayment:
    """The card payment of what is outstanding on the family's invoice. An unsucceeded one
    of the same amount is used again, so that one amount cannot be charged twice."""
    payments.lock(session)
    invoice = invoicing.own(session, invoice_id, family_id)
    received = payments.received_for(session, invoice)
    if rules.is_paid(invoice.total, received):
        raise ApiError(409, "invoice_paid", "The invoice is paid")
    amount = rules.outstanding(invoice.total, received)
    payment = session.scalar(
        select(CardPayment)
        .where(
            CardPayment.invoice_id == invoice.id,
            CardPayment.amount == amount,
            CardPayment.status != "succeeded",
        )
        .limit(1)
    )
    if payment is None:
        payment = CardPayment(invoice_id=invoice.id, amount=amount)
        session.add(payment)
        session.flush()
    return payment


def found(session: Session, payment_id: uuid.UUID) -> CardPayment:
    payment = session.get(CardPayment, payment_id)
    if payment is None:
        raise ApiError(404, "payment_not_found", "No such payment")
    return payment


def current(session: Session, payment_id: uuid.UUID) -> CardPayment:
    """The payment, if it may still be charged."""
    payment = found(session, payment_id)
    invoice = invoicing.found(session, payment.invoice_id)
    received = payments.received_for(session, invoice)
    if rules.is_paid(invoice.total, received):
        raise ApiError(409, "invoice_paid", "The invoice is paid")
    if payment.status == "succeeded" or payment.amount != rules.outstanding(invoice.total, received):
        raise ApiError(409, "payment_outdated", "Start the payment again")
    return payment


def result(session: Session, payment_id: uuid.UUID, status: str, amount: Decimal) -> None:
    """A verified callback. A success counts once, even if the invoice was paid meanwhile:
    the money was taken."""
    payments.lock(session)
    payment = found(session, payment_id)
    if amount != payment.amount:
        raise ApiError(422, "invalid_request", "Not the amount of this payment", fields=["amount"])
    if payment.status == "succeeded":
        return
    payment.status = status
    if status == "succeeded":
        invoice = invoicing.found(session, payment.invoice_id)
        payments.record(
            session, invoice, payment.amount, source="card", card_payment_id=payment.id
        )
