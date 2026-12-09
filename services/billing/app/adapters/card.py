"""Card payments behind one interface (contracts/adapters.md). Only the offline fake exists:
it moves no money, asks for no card data and uses no network."""

import secrets
from datetime import datetime
from typing import Protocol

from sqlalchemy.orm import Session

from app.db.models import FakeCard


class CardProvider(Protocol):
    def start(
        self,
        session: Session,
        reference: str,
        amount_czk: int,
        language: str,
        return_url: str,
    ) -> tuple[str, str]:
        """Returns (provider reference, where to send the browser)."""

    def status(self, session: Session, provider_ref: str) -> str:
        """started, succeeded, failed or cancelled."""

    def paid_at(self, session: Session, provider_ref: str) -> datetime | None:
        """When the payment succeeded."""

    def refund(self, session: Session, key: str, provider_ref: str, amount_czk: int) -> str:
        """succeeded or failed. Money goes back to the card of that payment. The same key
        never pays out twice. An error raised means "unknown": ask again with the same key."""


class FakeCardProvider:
    def start(
        self,
        session: Session,
        reference: str,
        amount_czk: int,
        language: str,
        return_url: str,
    ) -> tuple[str, str]:
        ref = secrets.token_urlsafe(16)
        session.add(
            FakeCard(
                ref=ref,
                reference=reference,
                amount=amount_czk,
                language=language,
                return_url=return_url,
                state="started",
            )
        )
        session.flush()
        return ref, f"/api/billing/test-card/{ref}"

    def status(self, session: Session, provider_ref: str) -> str:
        found = session.get(FakeCard, provider_ref)
        return found.state if found else "failed"

    def paid_at(self, session: Session, provider_ref: str) -> datetime | None:
        found = session.get(FakeCard, provider_ref)
        return found.paid_at if found else None

    def refund(self, session: Session, key: str, provider_ref: str, amount_czk: int) -> str:
        card = session.get(FakeCard, provider_ref, with_for_update=True)
        if card is None or card.state != "succeeded" or amount_czk != card.amount:
            return "failed"
        if card.refunded_key is not None:
            return "succeeded" if card.refunded_key == key else "failed"
        if card.refund_fails:
            card.refund_fails = False
            return "failed"
        card.refunded_key = key
        session.flush()
        return "succeeded"
