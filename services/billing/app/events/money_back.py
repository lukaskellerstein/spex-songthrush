"""Money for lessons the teacher or the school cancelled and nobody made up (FR-029)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EnrolmentCopy, Price, TermCopy
from app.domain import accounts, charges, discounts
from common.events import Event


def makeup_expired(session: Session, event: Event) -> None:
    d = event.data
    copy = session.get(EnrolmentCopy, uuid.UUID(d["enrolment_id"]))
    if copy is None:
        raise LookupError("enrolment not known yet")
    price, n = copy.price, copy.charged_n
    if price is None:
        # Not invoiced yet: the list price is what will be charged.
        term = session.get(TermCopy, copy.term_id)
        if term:
            price = session.scalar(
                select(Price.amount).where(
                    Price.school_year_id == term.school_year_id,
                    Price.course_id == copy.course_id,
                )
            )
        n = copy.n
    if price is None or n is None:
        raise LookupError("price not known")
    percent = 0
    if copy.discounted:
        # The rule of the enrolment's own term: a lesson of term 1 stays at 10 % (FR-006, FR-009).
        term = session.get(TermCopy, copy.term_id)
        if term is None:
            raise LookupError("term not known yet")
        percent = discounts.rule_for(session, term).percent
    amount = charges.money_back(price, n=n, lessons=len(d["lesson_ids"]), percent=percent)
    accounts.credit(
        session,
        copy.family_id,
        amount,
        "money_back",
        f"{len(d['lesson_ids'])}",
        f"makeup:{copy.id}",
    )
