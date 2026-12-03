"""Instrument rent and deposit (FR-034, FR-035). Never discounted."""

import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Instrument, Invoice, InvoiceLine, Rental, TermCopy

RENT = 900  # CZK for each term, in full whenever the rental starts
DEPOSIT = 2000  # once for as long as the rental continues


def _charged(session: Session, rental_id: uuid.UUID, kind: str, term_id: uuid.UUID | None) -> bool:
    query = (
        select(InvoiceLine.id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(InvoiceLine.rental_id == rental_id, InvoiceLine.kind == kind)
    )
    if term_id:
        query = query.where(Invoice.term_id == term_id)
    return session.scalar(query.limit(1)) is not None


def during(term: TermCopy) -> list[Any]:
    """Rentals that are open at some time of the term."""
    return [
        Rental.from_day <= term.last_day,
        or_(Rental.returned_on.is_(None), Rental.returned_on >= term.first_day),
    ]


def lines(session: Session, term: TermCopy, family_id: uuid.UUID) -> list[dict[str, Any]]:
    """What is not yet on an invoice."""
    query = (
        select(Rental, Instrument)
        .join(Instrument, Instrument.id == Rental.instrument_id)
        .where(Rental.family_id == family_id, *during(term))
        .order_by(Instrument.number)
    )
    found = []
    for rental, instrument in session.execute(query):
        label = f"{instrument.type} {instrument.size} ({instrument.number})".replace("  ", " ")
        for kind, amount, once_per_term in (("rent", RENT, True), ("deposit", DEPOSIT, False)):
            if not _charged(session, rental.id, kind, term.id if once_per_term else None):
                found.append(
                    {"kind": kind, "amount": amount, "rental_id": rental.id, "instrument": label}
                )
    return found


def deposit_to_repay(session: Session, rental: Rental) -> int:
    if rental.return_condition != "good" or rental.deposit_repaid_on:
        return 0
    return DEPOSIT if _charged(session, rental.id, "deposit", None) else 0
