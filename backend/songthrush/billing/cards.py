"""The one card provider interface, and the fake provider that runs offline.

A real provider replaces `FakeCardProvider` in billing/main.py: `checkout` gives the
address of its payment page, and its router receives the answer, which it must verify and
pass to `payments.card_result`.
"""

from typing import Literal, Protocol

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from songthrush.billing import invoicing, payments
from songthrush.billing.models import CardCheckout
from songthrush.common import auth
from songthrush.common.db import get_db


class CardProvider(Protocol):
    router: APIRouter

    def checkout(self, reference: str, hellers: int, language: str) -> str:
        """Where the parent goes to pay."""
        ...


TEXTS = {
    "cs": ("Zkušební platba kartou", "Žádné peníze se neposílají.", "Zaplatit", "Zamítnout"),
    "en": ("Test card payment", "No money is sent.", "Pay", "Decline"),
}


class FakeCardProvider:
    """A test page where the parent chooses success or failure. No money moves."""

    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/billing/fake-card")
        self.router.add_api_route("/{reference}", self.page, methods=["GET"])
        self.router.add_api_route("/{reference}/{outcome}", self.answer, methods=["POST"])

    def checkout(self, reference: str, hellers: int, language: str) -> str:
        return f"/api/billing/fake-card/{reference}?lang={language}"

    def _own(self, db: Session, reference: str, account_id: str) -> CardCheckout:
        checkout = db.get(CardCheckout, reference, with_for_update=True)
        if checkout is None or checkout.account_id != account_id:
            raise HTTPException(404, "not_found")
        return checkout

    def page(
        self,
        reference: str,
        lang: Literal["cs", "en"] = "cs",
        principal: auth.Principal = Depends(auth.require("parent")),
        db: Session = Depends(get_db),
    ) -> HTMLResponse:
        checkout = self._own(db, reference, principal.id)
        title, note, pay, decline = TEXTS[lang]
        # Only our own texts, a number and the checkout's own reference go into the page.
        action = f"/api/billing/fake-card/{checkout.reference}"
        return HTMLResponse(
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            f"<title>{title}</title><h1>{title}</h1><p>{note}</p>"
            f"<p>{invoicing.crowns(checkout.hellers)} Kč</p>"
            f'<form method="post" action="{action}/success"><button>{pay}</button></form>'
            f'<form method="post" action="{action}/failure"><button>{decline}</button></form>'
        )

    def answer(
        self,
        reference: str,
        outcome: Literal["success", "failure"],
        principal: auth.Principal = Depends(auth.require("parent")),
        db: Session = Depends(get_db),
    ) -> RedirectResponse:
        checkout = self._own(db, reference, principal.id)
        paid = outcome == "success"
        try:
            payments.card_result(db, checkout, paid)
        except payments.Refused as refused:
            raise HTTPException(409, str(refused)) from refused
        db.commit()
        return RedirectResponse(f"/my-invoices?card={'paid' if paid else 'failed'}", 303)
