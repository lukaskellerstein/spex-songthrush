"""Instrument rent and deposit (FR-034, FR-035). The deposit is never discounted; the rent is
discounted for a further child when the term's family discount covers it (004, R5)."""

import uuid
from collections.abc import Collection
from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Instrument, Invoice, InvoiceLine, Rental, StudentCopy, TermCopy
from app.domain.charges import DEPOSIT, RENT, Rule, rent_difference, rent_due

__all__ = ["DEPOSIT", "RENT", "deposit_to_repay", "during", "lines", "renting"]


def _charged(session: Session, rental_id: uuid.UUID, kind: str, term_id: uuid.UUID | None) -> bool:
    query = (
        select(InvoiceLine.id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(InvoiceLine.rental_id == rental_id, InvoiceLine.kind == kind)
    )
    if term_id:
        query = query.where(Invoice.term_id == term_id)
    return session.scalar(query.limit(1)) is not None


def rent_invoiced(session: Session, rental_id: uuid.UUID, term_id: uuid.UUID) -> int:
    """The rent of the rental for the term that is already on invoices, adjustments included."""
    return int(
        session.scalar(
            select(func.coalesce(func.sum(InvoiceLine.amount), 0))
            .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
            .where(
                InvoiceLine.rental_id == rental_id,
                InvoiceLine.kind.in_(("rent", "rent_adjustment")),
                Invoice.term_id == term_id,
            )
        )
        or 0
    )


def during(term: TermCopy) -> list[Any]:
    """Rentals that are open at some time of the term."""
    return [
        Rental.from_day <= term.last_day,
        or_(Rental.returned_on.is_(None), Rental.returned_on >= term.first_day),
    ]


def renting(session: Session, term: TermCopy, family_id: uuid.UUID) -> dict[uuid.UUID, date]:
    """The children of the family with an instrument during the term, with their birth dates."""
    query = (
        select(Rental.student_id, StudentCopy.birth_date)
        .join(StudentCopy, StudentCopy.id == Rental.student_id)
        .where(Rental.family_id == family_id, *during(term))
    )
    return {student: born for student, born in session.execute(query)}


def lines(
    session: Session,
    term: TermCopy,
    family_id: uuid.UUID,
    rule: Rule,
    further: Collection[Any],
) -> list[dict[str, Any]]:
    """What is not yet on an invoice. `further` holds the children with the family discount."""
    query = (
        select(Rental, Instrument)
        .join(Instrument, Instrument.id == Rental.instrument_id)
        .where(Rental.family_id == family_id, *during(term))
        .order_by(Instrument.number)
    )
    found = []
    for rental, instrument in session.execute(query):
        label = f"{instrument.type} {instrument.size} ({instrument.number})".replace("  ", " ")
        less = rule.covers_rent and rule.percent > 0 and rental.student_id in further
        due = rent_due(rule, rental.student_id in further)
        base = {
            "rental_id": rental.id,
            "instrument": label,
            "discounted": less,
            "percent": rule.percent if less else 0,
        }
        if not _charged(session, rental.id, "rent", term.id):
            found.append({"kind": "rent", "amount": due} | base)
        else:
            difference = rent_difference(due, rent_invoiced(session, rental.id, term.id))
            if difference:
                found.append({"kind": "rent_adjustment", "amount": difference} | base)
        if not _charged(session, rental.id, "deposit", None):
            found.append(
                {"kind": "deposit", "amount": DEPOSIT, "rental_id": rental.id, "instrument": label}
            )
    return found


def deposit_to_repay(session: Session, rental: Rental) -> int:
    if rental.return_condition != "good" or rental.deposit_repaid_on:
        return 0
    return DEPOSIT if _charged(session, rental.id, "deposit", None) else 0
