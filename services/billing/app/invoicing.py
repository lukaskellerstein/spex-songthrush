"""Invoices: what a family should be charged for a term, issuing, reading, money back.

Courses, instrument rent and deposits all go through the one builder `_plan_family`.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure, outbox
from songthrush_common.errors import ApiError

from . import payments, rules
from .config import Settings
from .models import (
    Credit,
    CreditUse,
    Enrolment,
    Family,
    Instrument,
    Invoice,
    InvoiceLine,
    Rental,
    RentalPrices,
    Term,
)


def _language_name(item, field: str, language: str) -> str:
    return getattr(item, f"{field}_{'en' if language == 'en' else 'cs'}")


# --- terms -------------------------------------------------------------------------------


def _year_and_number(enrolments: Sequence[Enrolment]) -> tuple[str | None, int | None]:
    """Of the term; unknown while only events from before these fields have arrived."""
    for enrolment in enrolments:
        if enrolment.year_name and enrolment.term_number:
            return enrolment.year_name, enrolment.term_number
    return None, None


def _names(year_name: str, number: int) -> tuple[str, str]:
    return f"{year_name}, {number}. pololetí", f"{year_name}, term {number}"


def term_names(enrolments: Sequence[Enrolment]) -> tuple[str, str]:
    """The term's name in Czech and English; of old events, the one name there is."""
    year, number = _year_and_number(enrolments)
    if year is None:
        return enrolments[0].term_name, enrolments[0].term_name
    return _names(year, number)


def _term_row(term_id: uuid.UUID, term: Term | None, enrolments: Sequence[Enrolment]) -> dict:
    """What school said of the term itself wins over what its enrolments carry."""
    if term is not None:
        year_name, number = term.year_name, term.number
        names = _names(year_name, number)
        start, end = term.starts_on, term.ends_on
    else:
        year_name, number = _year_and_number(enrolments)
        names = term_names(enrolments)
        # The newest data wins if the office has changed the dates meanwhile.
        newest = max(enrolments, key=lambda e: e.version)
        start, end = newest.term_start, newest.term_end
    return {
        "term_id": term_id,
        "year_name": year_name,
        "number": number,
        "name_cs": names[0],
        "name_en": names[1],
        "start": start,
        "end": end,
        "issue_from": rules.issue_from(start),
    }


def terms(session: Session) -> list[dict]:
    """The terms billing knows of: those school has said, and those somebody is
    enrolled in."""
    found: dict[uuid.UUID, list[Enrolment]] = {}
    for enrolment in session.scalars(
        select(Enrolment).order_by(Enrolment.term_start, Enrolment.term_id, Enrolment.enrolment_id)
    ):
        found.setdefault(enrolment.term_id, []).append(enrolment)
    said = {term.term_id: term for term in session.scalars(select(Term))}
    result = [
        _term_row(term_id, said.get(term_id), found.get(term_id, []))
        for term_id in found.keys() | said.keys()
    ]
    return sorted(result, key=lambda row: (row["start"], str(row["term_id"])))


# --- what to charge ----------------------------------------------------------------------


@dataclass
class Plan:
    """The invoice a family would get now."""

    family: Family
    term_names: tuple[str, str]
    lines: list[dict]  # the columns of InvoiceLine, in order
    credits: list[tuple[uuid.UUID, int]]  # credit id, amount taken off

    @property
    def total(self) -> int:
        return sum(line["amount"] for line in self.lines)


def _line(kind: str, student_name: str, amount: int, **columns) -> dict:
    return {
        "kind": kind,
        "student_id": None,
        "student_name": student_name,
        "enrolment_id": None,
        "course_name_cs": "",
        "course_name_en": "",
        "lesson_date": None,
        "term_price": None,
        "lessons_total": None,
        "lessons_billable": None,
        "rental_id": None,
        "rent_term_id": None,
        "amount": amount,
        **columns,
    }


def waiting_credits(session: Session, family_id: uuid.UUID | None = None) -> dict:
    """What is left of each credit, by its id."""
    used = dict(
        session.execute(
            select(CreditUse.credit_id, func.sum(CreditUse.amount)).group_by(CreditUse.credit_id)
        ).all()
    )
    query = select(Credit)
    if family_id is not None:
        query = query.where(Credit.family_id == family_id)
    return {c.id: (c, c.amount - int(used.get(c.id, 0))) for c in session.scalars(query)}


@dataclass(frozen=True)
class RentalDue:
    """What one rental of the family still has to be charged on an invoice of the term."""

    rental: Rental
    instrument: Instrument
    rent: bool
    deposit: bool


def rentals_due(
    session: Session, term_id: uuid.UUID, term_start: date
) -> dict[uuid.UUID, list[RentalDue]]:
    """By family: the rentals that cover the term and have its rent or the deposit open."""
    rented = set(
        session.scalars(
            select(InvoiceLine.rental_id).where(
                InvoiceLine.kind == "rent", InvoiceLine.rent_term_id == term_id
            )
        )
    )
    deposited = set(
        session.scalars(select(InvoiceLine.rental_id).where(InvoiceLine.kind == "deposit"))
    )
    due: dict[uuid.UUID, list[RentalDue]] = {}
    for rental, instrument in session.execute(
        select(Rental, Instrument)
        .join(Instrument, Instrument.id == Rental.instrument_id)
        .order_by(Rental.student_name, Instrument.number, Rental.rented_on, Rental.id)
    ):
        if not rules.rental_covers(
            term_id, term_start, rental.term_id, rental.term_start, rental.returned_on
        ):
            continue
        rent = rental.id not in rented
        deposit = rules.deposit_due(rental.id in deposited, rental.returned_good)
        if rent or deposit:
            due.setdefault(rental.family_id, []).append(
                RentalDue(rental, instrument, rent, deposit)
            )
    return due


def _rental_lines(session: Session, term_id: uuid.UUID, due: Sequence[RentalDue]) -> list[dict]:
    """Rent and deposit at the prices of the day; no discount on either (D7)."""
    if not due:
        return []
    prices = session.get(RentalPrices, 1)
    lines = []
    for item in due:
        instrument = item.instrument
        columns = {
            "student_id": item.rental.student_id,
            "rental_id": item.rental.id,
            "course_name_cs": rules.instrument_label(
                instrument.kind, instrument.size, instrument.number, "cs"
            ),
            "course_name_en": rules.instrument_label(
                instrument.kind, instrument.size, instrument.number, "en"
            ),
        }
        name = item.rental.student_name
        if item.rent:
            lines.append(_line("rent", name, prices.rent, rent_term_id=term_id, **columns))
        if item.deposit:
            lines.append(_line("deposit", name, prices.deposit, **columns))
    return lines


def _course_lines(
    enrolments: Sequence[Enrolment],
    invoiced: Sequence[InvoiceLine],
    candidates: Sequence[Enrolment],
) -> list[dict]:
    """The new courses and the change of discounts; nothing unless there is a new course
    and the whole course part is above 0."""
    new = {}
    for enrolment in candidates:
        amount = rules.course_amount(
            enrolment.term_price, enrolment.lessons_billable, enrolment.lessons_total
        )
        if amount > 0:
            new[enrolment.enrolment_id] = (enrolment, amount)
    # What was invoiced stays owed as it was (A6), whatever happened to the enrolment.
    charges = [
        rules.Charge(line.student_id, line.enrolment_id, line.amount, True)
        for line in invoiced
        if line.kind == "course"
    ]
    charges += [
        rules.Charge(enrolment.student_id, enrolment.enrolment_id, amount, False)
        for enrolment, amount in new.values()
    ]
    given: dict[uuid.UUID, int] = {}
    for line in invoiced:
        if line.kind == "discount":
            given[line.student_id] = given.get(line.student_id, 0) - line.amount
    part = rules.course_part(charges, given)
    if not part.issue:
        return []

    names = {line.student_id: line.student_name for line in invoiced if line.student_id}
    names |= {e.student_id: e.student_name for e in sorted(enrolments, key=lambda e: e.version)}
    students = {c.student_id for c in part.new} | set(part.discounts)
    lines = []
    for student in sorted(students, key=lambda s: (names[s], str(s))):
        courses = sorted(
            (new[c.enrolment_id] for c in part.new if c.student_id == student),
            key=lambda item: (item[0].course_name, str(item[0].enrolment_id)),
        )
        for enrolment, amount in courses:
            lines.append(
                _line(
                    "course",
                    names[student],
                    amount,
                    student_id=student,
                    enrolment_id=enrolment.enrolment_id,
                    course_name_cs=enrolment.course_name_cs or enrolment.course_name,
                    course_name_en=enrolment.course_name_en or enrolment.course_name,
                    term_price=enrolment.term_price,
                    lessons_total=enrolment.lessons_total,
                    lessons_billable=enrolment.lessons_billable,
                )
            )
        if student in part.discounts:
            lines.append(
                _line("discount", names[student], -part.discounts[student], student_id=student)
            )

    return lines


def _plan_family(
    session: Session,
    family: Family,
    term_id: uuid.UUID,
    names: tuple[str, str],
    enrolments: Sequence[Enrolment],
    invoiced: Sequence[InvoiceLine],
    candidates: Sequence[Enrolment],
    rentals: Sequence[RentalDue],
) -> Plan | None:
    """`enrolments` are the family's in the term, `invoiced` the lines it already has for
    the term, `candidates` the enrolments to charge that are on none of them (see
    `_chargeable`), `rentals` what its instruments still owe for it."""
    lines = _course_lines(enrolments, invoiced, candidates)
    lines += _rental_lines(session, term_id, rentals)
    if not lines:
        return None

    credits = waiting_credits(session, family.family_id)
    used = rules.allocate_credits(
        (rules.Waiting(c.id, c.lesson_date, left) for c, left in credits.values()),
        sum(line["amount"] for line in lines),
    )
    for credit_id, amount in used:
        credit = credits[credit_id][0]
        lines.append(
            _line(
                "money_back",
                credit.student_name,
                -amount,
                course_name_cs=credit.course_name_cs,
                course_name_en=credit.course_name_en,
                lesson_date=credit.lesson_date,
            )
        )
    return Plan(family, names, lines, used)


def erased_families(session: Session) -> set[uuid.UUID]:
    """They get no invoice and no money back. Read under `payments.lock` to write."""
    return set(session.scalars(select(erasure.ErasedFamily.family_id)))


def _chargeable(enrolment: Enrolment) -> bool:
    """Running, or ended from a date with lessons had before it. Ended without a date
    (before school sent one) gives nothing."""
    if enrolment.status == "active":
        return True
    return enrolment.end_date is not None and enrolment.lessons_billable > 0


def plan_term(session: Session, term_id: uuid.UUID) -> tuple[list[Plan], list[dict]]:
    """The invoices that issuing the term would make now, in family-id order, and the
    families that cannot be invoiced with the reason."""
    every = session.scalars(
        select(Enrolment)
        .where(Enrolment.term_id == term_id)
        .order_by(Enrolment.student_name, Enrolment.enrolment_id)
    ).all()
    said = session.get(Term, term_id)
    if not every and said is None:
        raise ApiError(404, "term_not_found", "No such term")
    by_family: dict[uuid.UUID, list[Enrolment]] = {}
    for enrolment in every:
        by_family.setdefault(enrolment.family_id, []).append(enrolment)
    term = _term_row(term_id, said, every)
    term_start = term["start"]
    due = rentals_due(session, term_id, term_start)
    invoiced: dict[uuid.UUID, list[InvoiceLine]] = {}
    for line, family_id in session.execute(
        select(InvoiceLine, Invoice.family_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.term_id == term_id)
        .order_by(Invoice.year, Invoice.seq, InvoiceLine.position)
    ):
        invoiced.setdefault(family_id, []).append(line)

    plans, skipped = [], []
    for family_id in sorted((set(by_family) | set(due)) - erased_families(session), key=str):
        enrolments = by_family.get(family_id, [])
        rentals = due.get(family_id, [])
        lines = invoiced.get(family_id, [])
        done = {line.enrolment_id for line in lines if line.kind == "course"}
        candidates = [e for e in enrolments if _chargeable(e) and e.enrolment_id not in done]
        if not candidates and not rentals:
            continue
        family = session.get(Family, family_id)
        reason = None
        if any(e.term_price is None for e in candidates):
            reason = "price_not_set"
        elif family is None:
            reason = "family_unknown"
        if reason:
            skipped.append(
                {
                    "family_id": family_id,
                    "family_name": family.name if family else None,
                    "student_names": list(
                        dict.fromkeys(
                            [e.student_name for e in candidates]
                            + [item.rental.student_name for item in rentals]
                        )
                    ),
                    "reason": reason,
                }
            )
            continue
        plan = _plan_family(
            session,
            family,
            term_id,
            # A family with only a rental takes the term's name from school or the others.
            (term["name_cs"], term["name_en"]),
            enrolments,
            lines,
            candidates,
            rentals,
        )
        if plan is not None:
            plans.append(plan)
    return plans, skipped


def line_row(line: dict | InvoiceLine) -> dict:
    get = line.get if isinstance(line, dict) else lambda name: getattr(line, name)
    return {
        name: get(name)
        for name in (
            "kind",
            "student_name",
            "course_name_cs",
            "course_name_en",
            "lesson_date",
            "term_price",
            "lessons_total",
            "lessons_billable",
            "amount",
        )
    }


def preview(session: Session, term_id: uuid.UUID) -> dict:
    """What issuing would make; writes nothing."""
    plans, skipped = plan_term(session, term_id)
    term = next(t for t in terms(session) if t["term_id"] == term_id)
    return {
        "term": term,
        "families": [
            {
                "family_id": plan.family.family_id,
                "family_name": plan.family.name,
                "total": plan.total,
                "lines": [line_row(line) for line in plan.lines],
            }
            for plan in plans
        ],
        "skipped": skipped,
    }


# --- issuing -----------------------------------------------------------------------------


def _school_details(invoice: Invoice) -> dict:
    """Only those that were set on the day of issue."""
    details = {
        "school_address": invoice.school_address,
        "school_company_id": invoice.school_company_id,
    }
    return {name: value for name, value in details.items() if value}


def _publish_issued(session: Session, invoice: Invoice, plan: Plan, cards: bool) -> None:
    language = plan.family.language
    outbox.publish(
        session,
        "billing.invoice_issued",
        {
            "invoice_id": invoice.id,
            "number": invoice.number,
            "family_id": invoice.family_id,
            "total": invoice.total,
            "due_date": invoice.due_on,
            "variable_symbol": invoice.variable_symbol,
            "term_name": plan.term_names[1 if language == "en" else 0],
            "account_name": invoice.account_name,
            "account_number": invoice.account_number,
            "card": cards,
            **_school_details(invoice),
            "lines": [
                {
                    "kind": line["kind"],
                    "student_name": line["student_name"],
                    "course_name": line["course_name_en" if language == "en" else "course_name_cs"],
                    "lesson_date": line["lesson_date"],
                    "amount": line["amount"],
                }
                for line in plan.lines
            ],
        },
    )


def issue(session: Session, term_id: uuid.UUID, settings: Settings) -> dict:
    """Issue every invoice of the term that is due, in one transaction: the numbers are
    the next ones of the year, and a failure leaves none of them used (INV-2)."""
    payments.lock(session)
    plans, skipped = plan_term(session, term_id)
    today = clock.today()
    seq = session.scalar(select(func.max(Invoice.seq)).where(Invoice.year == today.year)) or 0
    issued = []
    for plan in plans:
        seq += 1
        number = rules.invoice_number(today.year, seq)
        invoice = Invoice(
            id=uuid.uuid4(),
            year=today.year,
            seq=seq,
            number=number,
            variable_symbol=rules.variable_symbol(number),
            family_id=plan.family.family_id,
            term_id=term_id,
            issued_on=today,
            due_on=rules.due_date(today),
            total=plan.total,
            family_name=plan.family.name,
            parent_name=plan.family.parent_name,
            address=plan.family.address,
            term_name_cs=plan.term_names[0],
            term_name_en=plan.term_names[1],
            account_name=settings.school_account_name,
            account_number=settings.school_account_number,
            school_address=settings.school_address.strip(),
            school_company_id=settings.school_company_id.strip(),
        )
        session.add(invoice)
        session.flush()
        session.add_all(
            InvoiceLine(invoice_id=invoice.id, position=position, **line)
            for position, line in enumerate(plan.lines, start=1)
        )
        session.add_all(
            CreditUse(credit_id=credit_id, invoice_id=invoice.id, amount=amount, used_on=today)
            for credit_id, amount in plan.credits
        )
        session.flush()
        _publish_issued(session, invoice, plan, settings.cards_offered)
        issued.append(invoice)
    return {"issued": [summary(invoice, payments.ZERO) for invoice in issued], "skipped": skipped}


# --- reading -----------------------------------------------------------------------------


def summary(invoice: Invoice, received: Decimal) -> dict:
    return {
        "id": invoice.id,
        "number": invoice.number,
        "family_id": invoice.family_id,
        "family_name": invoice.family_name,
        "term_name_cs": invoice.term_name_cs,
        "term_name_en": invoice.term_name_en,
        "issued_on": invoice.issued_on,
        "due_on": invoice.due_on,
        "total": invoice.total,
        "variable_symbol": invoice.variable_symbol,
        "paid": payments.amount_text(received),
        "outstanding": payments.amount_text(rules.outstanding(invoice.total, received)),
        "state": "paid" if rules.is_paid(invoice.total, received) else "unpaid",
    }


def invoices(session: Session, family_id: uuid.UUID | None = None) -> list[dict]:
    """Newest first; with `family_id`, that family's only."""
    query = select(Invoice).order_by(Invoice.year.desc(), Invoice.seq.desc())
    if family_id is not None:
        query = query.where(Invoice.family_id == family_id)
    sums = payments.received(session)
    return [summary(i, sums.get(i.id, payments.ZERO)) for i in session.scalars(query)]


def not_found() -> ApiError:
    return ApiError(404, "invoice_not_found", "No such invoice")


def found(session: Session, invoice_id: uuid.UUID) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise not_found()
    return invoice


def own(session: Session, invoice_id: uuid.UUID, family_id: uuid.UUID | None) -> Invoice:
    """A parent's invoice: another family's is as if there were none (INV-4)."""
    invoice = found(session, invoice_id)
    if invoice.family_id != family_id:
        raise not_found()
    return invoice


def language_of(session: Session, family_id: uuid.UUID) -> str:
    family = session.get(Family, family_id)
    return family.language if family else "cs"


def document(session: Session, invoice: Invoice) -> dict:
    """Everything the printable page shows."""
    lines = session.scalars(
        select(InvoiceLine)
        .where(InvoiceLine.invoice_id == invoice.id)
        .order_by(InvoiceLine.position)
    )
    return {
        **summary(invoice, payments.received_for(session, invoice)),
        "parent_name": invoice.parent_name,
        "address": invoice.address,
        "language": language_of(session, invoice.family_id),
        "account_name": invoice.account_name,
        "account_number": invoice.account_number,
        "school_address": invoice.school_address,
        "school_company_id": invoice.school_company_id,
        "lines": [line_row(line) for line in lines],
    }


# --- money back --------------------------------------------------------------------------


def _money_back_amount(session: Session, data: dict) -> int:
    """One lesson at what was invoiced: the term price // the lessons of the enrolment's
    course line, whatever the price or the calendar say now. Not invoiced (or an event
    from before it named the enrolment): the amount school says."""
    if data.get("enrolment_id"):
        line = session.scalar(
            select(InvoiceLine)
            .where(
                InvoiceLine.kind == "course",
                InvoiceLine.enrolment_id == uuid.UUID(data["enrolment_id"]),
            )
            .limit(1)
        )
        if line is not None and line.term_price is not None and line.lessons_total:
            return line.term_price // line.lessons_total
    return int(data["amount"])


def add_credit(session: Session, data: dict) -> None:
    """One credit per refund and per lesson, however often it is said."""
    payments.lock(session)
    if erasure.erased(session, data["family_id"]):
        return
    course_name = data["course_name"]
    session.execute(
        insert(Credit)
        .values(
            id=uuid.UUID(data["refund_id"]),
            lesson_id=uuid.UUID(data["lesson_id"]),
            family_id=uuid.UUID(data["family_id"]),
            student_name=data["student_name"],
            course_name_cs=data.get("course_name_cs") or course_name,
            course_name_en=data.get("course_name_en") or course_name,
            lesson_date=date.fromisoformat(data["lesson_date"]),
            amount=_money_back_amount(session, data),
            term_id=uuid.UUID(data["term_id"]),
            received_at=clock.now(),
        )
        .on_conflict_do_nothing()
    )


def _families_to_invoice(session: Session) -> set[uuid.UUID]:
    """Those an invoice of some term is still to be made for, or would be but for what
    is missing."""
    families = set()
    for term in terms(session):
        plans, skipped = plan_term(session, term["term_id"])
        families |= {plan.family.family_id for plan in plans}
        families |= {family["family_id"] for family in skipped}
    return families


def credit_rows(session: Session) -> list[dict]:
    """All money back, with what is still waiting and where the rest went."""
    uses: dict[uuid.UUID, list[dict]] = {}
    for use, number in session.execute(
        select(CreditUse, Invoice.number)
        .outerjoin(Invoice, Invoice.id == CreditUse.invoice_id)
        .order_by(CreditUse.used_on, Invoice.number)
    ):
        uses.setdefault(use.credit_id, []).append(
            {
                "invoice_id": use.invoice_id,
                "invoice_number": number,
                "amount": use.amount,
                "note": use.note,
                "date": use.used_on,
            }
        )
    names = dict(session.execute(select(Family.family_id, Family.name)).all())
    gone = erased_families(session)
    invoiced_next = _families_to_invoice(session)
    rows = [
        {
            "id": credit.id,
            "family_id": credit.family_id,
            "family_name": names.get(credit.family_id, ""),
            "student_name": credit.student_name,
            "course_name_cs": credit.course_name_cs,
            "course_name_en": credit.course_name_en,
            "lesson_date": credit.lesson_date,
            "amount": credit.amount,
            "remaining": remaining,
            "uses": uses.get(credit.id, []),
            # False: nothing is left that an invoice would be made for (A1).
            "next_invoice": credit.family_id in invoiced_next,
        }
        for credit, remaining in waiting_credits(session).values()
        if credit.family_id not in gone
    ]
    return sorted(rows, key=lambda r: (r["family_name"], r["lesson_date"], str(r["id"])))


def repay(session: Session, credit_id: uuid.UUID, note: str | None) -> None:
    """The office has sent what is left of a credit by bank transfer."""
    payments.lock(session)
    credit = session.get(Credit, credit_id)
    if credit is None or erasure.erased(session, credit.family_id):
        raise ApiError(404, "credit_not_found", "No such money back")
    remaining = waiting_credits(session, credit.family_id)[credit.id][1]
    if remaining <= 0:
        raise ApiError(409, "credit_used", "Nothing of it is waiting")
    session.add(
        CreditUse(credit_id=credit.id, amount=remaining, note=note, used_on=clock.today())
    )
    session.flush()
