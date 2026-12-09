"""One invoice per family and term, then additional ones for what changed (FR-025 to FR-027).

Every invoice is made in its own transaction while the number counter is locked, so numbers
have no gaps, a run can be repeated, and two runs cannot charge the same thing twice."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import (
    CourseCopy,
    CreditNote,
    EnrolmentCopy,
    FamilyCopy,
    Invoice,
    InvoiceLine,
    NumberCounter,
    Price,
    Rental,
    SchoolDetails,
    StudentCopy,
    TermCopy,
    shared,
)
from app.domain import accounts, charges, credit, discounts, journal, rentals
from common import clock, events
from common.db import Database
from common.web import conflict

INVOICING_LEAD = timedelta(days=14)
PAYMENT_TERM = timedelta(days=14)
# Only these cost anything; offered places and unconfirmed ones are not charged.
CHARGED = ("active", "ended", "lapsed")


@dataclass
class Draft:
    family_id: uuid.UUID
    lines: list[dict[str, Any]]
    priced: list[tuple[EnrolmentCopy, int, int, int, bool]]  # copy, price, n, k, discounted

    @property
    def charged(self) -> int:
        return sum(line["amount"] for line in self.lines)


def next_number(session: Session, series: str, prefix: str = "") -> str:
    """The counter row stays locked until the transaction ends."""
    year = clock.today().year
    lock_counter(session, series)
    counter = session.get(NumberCounter, (series, year), with_for_update=True)
    assert counter
    counter.last += 1
    session.flush()
    return f"{prefix}{year}-{counter.last:04d}"


def lock_counter(session: Session, series: str) -> None:
    year = clock.today().year
    session.execute(
        insert(NumberCounter).values(series=series, year=year, last=0).on_conflict_do_nothing()
    )
    session.execute(
        select(NumberCounter.last)
        .where(NumberCounter.series == series, NumberCounter.year == year)
        .with_for_update()
    )


def term_ready(session: Session, term_id: uuid.UUID) -> TermCopy:
    term = session.get(TermCopy, term_id)
    if term is None:
        raise conflict("unknown_term")
    today = clock.today()
    if term.confirm_by and today <= term.confirm_by:
        raise conflict("confirmation_still_open")
    if today < term.first_day - INVOICING_LEAD:
        raise conflict("too_early_to_invoice")
    if session.get(SchoolDetails, 1) is None:
        raise conflict("school_details_missing")
    return term


def invoiced_amount(session: Session, enrolment_id: uuid.UUID) -> int:
    lines = session.scalar(
        select(func.coalesce(func.sum(InvoiceLine.amount), 0)).where(
            InvoiceLine.enrolment_id == enrolment_id,
            InvoiceLine.kind.in_(("course", "adjustment")),
        )
    )
    notes = session.scalar(
        select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
            CreditNote.enrolment_id == enrolment_id
        )
    )
    return int(lines or 0) - int(notes or 0)


def due_nothing(copy: EnrolmentCopy) -> bool:
    return copy.state == "lapsed" or (copy.state == "ended" and not copy.any_lesson_taken)


def draft(session: Session, term: TermCopy, family_id: uuid.UUID) -> Draft:
    """What an invoice for the family would hold now. Nothing is changed."""
    copies = session.scalars(
        select(EnrolmentCopy)
        .where(
            EnrolmentCopy.family_id == family_id,
            EnrolmentCopy.term_id == term.id,
            EnrolmentCopy.state.in_(CHARGED),
        )
        .order_by(EnrolmentCopy.student_id, EnrolmentCopy.id)
    ).all()
    rule = discounts.rule_for(session, term)
    renting = rentals.renting(session, term, family_id)
    prices = dict(
        session.execute(
            select(Price.course_id, Price.amount).where(Price.school_year_id == term.school_year_id)
        ).all()
    )
    students: dict[uuid.UUID, StudentCopy] = {}
    items: dict[uuid.UUID, charges.Charge] = {}
    terms: dict[uuid.UUID, tuple[EnrolmentCopy, int, int, int]] = {}
    for copy in copies:
        student = session.get(StudentCopy, copy.student_id)
        if student is None:
            raise conflict("data_still_arriving")
        students[student.id] = student
        invoiced = invoiced_amount(session, copy.id)
        # The price and the lesson counts are those of the first charge (R8).
        price = copy.price if copy.price is not None else prices.get(copy.course_id)
        if price is None:
            if due_nothing(copy):
                continue
            course = session.get(CourseCopy, copy.course_id)
            raise conflict("price_missing", course=course.name_cs if course else "")
        n = copy.charged_n if copy.charged_n is not None else copy.n
        k = copy.charged_k if copy.charged_k is not None else copy.k
        terms[copy.id] = (copy, price, n, k)
        items[copy.id] = charges.Charge(
            enrolment=copy.id,
            student=student.id,
            born=student.birth_date,
            price=price,
            n=n,
            k=k,
            due_nothing=due_nothing(copy),
            invoiced=invoiced,
        )
    lines, priced = [], []
    further = charges.discounted(list(items.values()), renting) if rule.percent else set()
    for line in charges.lines(list(items.values()), rule, renting):
        copy, price, n, k = terms[line.enrolment]  # type: ignore[index]
        course = session.get(CourseCopy, copy.course_id)
        if course is None:
            raise conflict("data_still_arriving")
        lines.append(
            {
                "kind": "course" if line.first else "adjustment",
                "enrolment_id": copy.id,
                "amount": line.amount,
                "student": students[copy.student_id].name,
                "course_cs": course.name_cs,
                "course_en": course.name_en,
                "lessons": k,
                "of": n,
                "discounted": line.discounted,
                "percent": line.percent,
            }
        )
        priced.append((copy, price, n, k, line.discounted))
    lines += rentals.lines(session, term, family_id, rule, further)
    return Draft(family_id, lines, priced)


def families_of(session: Session, term_id: uuid.UUID) -> list[uuid.UUID]:
    """Families with lessons in the term or an instrument during it."""
    term = session.get(TermCopy, term_id)
    assert term
    studying = select(EnrolmentCopy.family_id).where(
        EnrolmentCopy.term_id == term_id, EnrolmentCopy.state.in_(CHARGED)
    )
    renting = select(Rental.family_id).where(*rentals.during(term))
    return sorted(set(session.scalars(studying)) | set(session.scalars(renting)))


def issue(session: Session, term: TermCopy, family_id: uuid.UUID, who: str) -> Invoice | None:
    lock_counter(session, "invoice")
    found = draft(session, term, family_id)
    if not found.lines:
        return None
    family = session.get(FamilyCopy, family_id)
    details = session.get(SchoolDetails, 1)
    if family is None or details is None:
        raise conflict("data_still_arriving")
    credit_line, total = credit.settle(found.charged, accounts.balance(session, family_id))
    lines = list(found.lines)
    if credit_line:
        lines.append({"kind": "credit_used", "amount": credit_line})
    number = next_number(session, "invoice")
    today = clock.today()
    invoice = Invoice(
        number=number,
        family_id=family_id,
        term_id=term.id,
        issued_on=today,
        due_on=today + PAYMENT_TERM,
        total=total,
        state="issued",
        snapshot={
            "school": {
                "name": details.name,
                "address": details.address,
                "company_id": details.company_id,
                "bank_account": details.bank_account,
            },
            "family": [c["name"] for c in family.contacts],
            "language": family.language,
            "term": f"{term.year_label} / {term.number}",
            "lines": [
                {k: str(v) if isinstance(v, uuid.UUID) else v for k, v in line.items()}
                for line in lines
            ],
        },
    )
    session.add(invoice)
    session.flush()
    for line in lines:
        session.add(
            InvoiceLine(
                invoice_id=invoice.id,
                kind=line["kind"],
                enrolment_id=line.get("enrolment_id"),
                rental_id=line.get("rental_id"),
                amount=line["amount"],
            )
        )
    for copy, price, n, k, less in found.priced:
        copy.price, copy.charged_n, copy.charged_k, copy.discounted = price, n, k, less
    accounts.credit(
        session,
        family_id,
        credit_line,
        "used" if credit_line < 0 else "adjustment",
        number,
        f"invoice:{invoice.id}",
    )
    session.flush()
    if total == 0:
        invoice.state = "paid"
    announced = {
        "number": number,
        "family_id": family_id,
        "enrolment_ids": [x["enrolment_id"] for x in found.lines if "enrolment_id" in x],
        "total": total,
        "due_on": invoice.due_on,
        "variable_symbol": symbol(number),
    }
    # Written down before anything can announce it (R11).
    journal.invoice(session, invoice, announced)
    events.publish(session, shared, "invoice_issued", announced)
    shared.record(session, who, "invoice", invoice.id, None, {"number": number, "total": total})
    return invoice


def symbol(number: str) -> str:
    return number.replace("-", "")


def run(db: Database, term_id: uuid.UUID, who: str) -> list[str]:
    """Resumable: a family already invoiced has nothing left to charge."""
    with db.transaction() as session:
        term_ready(session, term_id)
        families = families_of(session, term_id)
        term = session.get(TermCopy, term_id)
        assert term
        for family_id in families:  # refuse before sending any invoice
            draft(session, term, family_id)
    numbers = []
    for family_id in families:
        with db.transaction() as session:
            term = session.get(TermCopy, term_id)
            assert term
            invoice = issue(session, term, family_id, who)
            if invoice:
                numbers.append(invoice.number)
    return numbers
