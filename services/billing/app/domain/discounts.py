"""Which family discount a term has (004, R1 to R3). The rule belongs to the term of the charge."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FamilyDiscount, Invoice, TermCopy
from app.domain.charges import Rule
from common.web import conflict


def rule_for(session: Session, term: TermCopy) -> Rule:
    """The term's rule; a term without one is refused, never guessed (constitution II)."""
    row = session.scalar(
        select(FamilyDiscount).where(
            FamilyDiscount.school_year_id == term.school_year_id,
            FamilyDiscount.term_number == term.number,
        )
    )
    if row is None:
        raise conflict("discount_rule_missing", term=f"{term.year_label} / {term.number}")
    return Rule(row.percent, row.covers_rent)


def locked(session: Session, school_year_id: uuid.UUID, term_number: int) -> bool:
    """True once an invoice exists for the term: its discount can no longer change."""
    query = (
        select(Invoice.id)
        .join(TermCopy, TermCopy.id == Invoice.term_id)
        .where(TermCopy.school_year_id == school_year_id, TermCopy.number == term_number)
        .limit(1)
    )
    return session.scalar(query) is not None
