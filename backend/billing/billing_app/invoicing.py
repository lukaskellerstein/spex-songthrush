"""What each family owes for a term, and the invoices with numbers without gaps."""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import clock, db as database, events
from st_common.clock import add_years
from st_common.config import env
from st_common.errors import AppError, not_found

from . import money
from .models import (Enrolment, Family, Invoice, InvoiceLine, LessonRecord, Payment, Price, RefundPaid,
                     Rental, Term)

DUE_DAYS = 14
REMINDER_DAYS = 7
BLOCK_DAYS = 30
LOCK = 2


def lock(db: Session) -> None:
    database.lock(db, LOCK)


def issuer() -> dict:
    return {"name": env("SCHOOL_NAME", "Songthrush"), "address": env("SCHOOL_ADDRESS", "Brno"),
            "company_id": env("SCHOOL_COMPANY_ID", ""), "bank_account": env("SCHOOL_BANK_ACCOUNT", "")}


def term_label(term: Term) -> str:
    return f"{term.school_year} / {term.number}"


def prices(db: Session, school_year: str) -> dict[str, int]:
    return {p.code: p.amount for p in db.scalars(select(Price).where(Price.school_year == school_year))}


def price(table: dict, code: str, school_year: str) -> int:
    if code not in table:
        raise AppError("price_missing", code=code, school_year=school_year)
    return table[code]


def _live_lines(db: Session, *where) -> list[InvoiceLine]:
    return list(db.scalars(select(InvoiceLine).join(Invoice, InvoiceLine.invoice_id == Invoice.id)
                           .where(Invoice.status != "cancelled", *where)))


def refunds_owed(db: Session, today: date) -> dict[str, list[dict]]:
    """Money back by family: individual lessons that the teacher or the school cancelled, with
    no make-up lesson by the end of their term, and not paid back yet."""
    done = {(x.lesson_id, x.child_id) for x in _live_lines(db, InvoiceLine.kind == "refund")}
    done |= {(x.lesson_id, x.child_id) for x in db.scalars(select(RefundPaid))}
    charged = {x.enrolment_id: x for x in _live_lines(db, InvoiceLine.kind == "course")}
    made_up = set()
    for x in db.scalars(select(LessonRecord).where(
            LessonRecord.kind == "makeup", LessonRecord.deleted.is_(False), LessonRecord.cancelled.is_(False))):
        made_up |= {(x.original_lesson_id, m["child_id"]) for m in x.marks}
    result: dict[str, list[dict]] = defaultdict(list)
    rows = db.scalars(select(LessonRecord).join(Term, LessonRecord.term_id == Term.id).where(
        LessonRecord.kind == "regular", LessonRecord.deleted.is_(False), LessonRecord.cancelled.is_(True),
        Term.end_date < today).order_by(LessonRecord.date))
    for lesson in rows:
        if not lesson.course.get("instrument"):
            continue  # group lessons are moved, not paid back
        for mark in lesson.marks:
            key = (lesson.id, mark["child_id"])
            line = charged.get(mark["enrolment_id"])
            # Only money that was charged can come back.
            if key in done or key in made_up or not line:
                continue
            result[mark["family_id"]].append({
                "kind": "refund", "lesson_id": lesson.id, "child_id": mark["child_id"],
                "amount": -money.lesson_value(line.details["price"], line.details["lessons_total"]),
                "details": {"child": mark["child_name"], "course": lesson.course,
                            "date": lesson.date.isoformat()},
            })
    return result


def preview(db: Session, term: Term, today: date) -> list[dict]:
    """The invoices that would be issued for this term now: for each family, whatever of the
    term is not on an invoice yet."""
    table = prices(db, term.school_year)
    billed = {x.enrolment_id for x in _live_lines(db, InvoiceLine.kind == "course")}
    deposits = {x.rental_id for x in _live_lines(db, InvoiceLine.kind == "deposit")}
    rents = {x.rental_id for x in _live_lines(
        db, InvoiceLine.kind == "rent", Invoice.term_id == term.id)}
    new: dict[str, list[dict]] = defaultdict(list)

    for e in db.scalars(select(Enrolment).where(Enrolment.term_id == term.id)
                        .order_by(Enrolment.child_name, Enrolment.id)):
        if e.id in billed or e.lessons_billable <= 0:
            continue
        full = price(table, e.price_code, term.school_year)
        new[e.family_id].append({
            "kind": "course", "enrolment_id": e.id, "child_id": e.child_id,
            "amount": money.course_charge(full, e.lessons_billable, e.lessons_total),
            "details": {"child": e.child_name, "course": e.course, "price": full,
                        "lessons": e.lessons_billable, "lessons_total": e.lessons_total},
        })

    for rental in db.scalars(select(Rental).join(Term, Rental.term_id == Term.id)
                             .where(Term.start_date <= term.start_date).order_by(Rental.rented_on)):
        if rental.returned_on and rental.returned_on < term.start_date:
            continue
        details = {"child": rental.child_name, "instrument": rental.instrument.kind,
                   "number": rental.instrument.number}
        for kind, code, there in (("rent", "instrument-rent", rents),
                                  ("deposit", "instrument-deposit", deposits)):
            if rental.id in there or (kind == "deposit" and rental.returned_on):
                continue
            new[rental.family_id].append({
                "kind": kind, "rental_id": rental.id, "child_id": rental.child_id,
                "amount": price(table, code, term.school_year), "details": details})

    owed = refunds_owed(db, today)
    result = []
    for family in db.scalars(select(Family).where(Family.id.in_(list(new))).order_by(Family.name)):
        lines = new[family.id]
        lines += _discounts(db, family.id, term, lines)
        total = sum(x["amount"] for x in lines)
        for refund in owed.get(family.id, []):
            # An invoice never goes below zero; the rest waits for the next one.
            if total + refund["amount"] >= 0:
                lines.append(refund)
                total += refund["amount"]
        result.append({"family_id": family.id, "family_name": family.name, "lines": lines, "total": total})
    return result


def _discounts(db: Session, family_id: str, term: Term, new: list[dict]) -> list[dict]:
    """The family discount over the whole term, minus what earlier invoices gave. What it
    covers and how much it is depends on the term (see money.sibling_rule)."""
    percent, kinds = money.sibling_rule(term.start_date)
    if not any(x["kind"] in kinds for x in new):
        return []
    totals: dict[str, int] = defaultdict(int)
    granted: dict[str, int] = defaultdict(int)
    names: dict[str, str] = {}
    for line in _live_lines(db, Invoice.family_id == family_id, Invoice.term_id == term.id,
                            InvoiceLine.kind.in_([*kinds, "discount"])):
        names[line.child_id] = line.details["child"]
        if line.kind != "discount":
            totals[line.child_id] += line.amount
        else:
            granted[line.child_id] -= line.amount
    for line in new:
        if line["kind"] in kinds:
            names[line["child_id"]] = line["details"]["child"]
            totals[line["child_id"]] += line["amount"]
    target = money.sibling_discounts(dict(totals), percent)
    return [{"kind": "discount", "child_id": child, "amount": granted.get(child, 0) - target.get(child, 0),
             "details": {"child": names[child], "percent": percent}}
            for child in sorted(set(target) | set(granted), key=lambda c: names[c])
            if target.get(child, 0) != granted.get(child, 0)]


def issue(db: Session, term: Term, family_ids: list[str] | None = None) -> list[Invoice]:
    lock(db)  # numbers go up with no gaps: one writer at a time, in one transaction
    today = clock.today()
    wanted = [x for x in preview(db, term, today) if family_ids is None or x["family_id"] in family_ids]
    seq = db.scalar(select(func.coalesce(func.max(Invoice.seq), 0)).where(Invoice.year == today.year))
    made = []
    for draft in wanted:
        family = db.get(Family, draft["family_id"])
        seq += 1
        invoice = Invoice(
            number=f"{today.year}-{seq:04d}", year=today.year, seq=seq, family_id=family.id, term_id=term.id,
            term_label=term_label(term), issued_on=today, due_on=today + timedelta(days=DUE_DAYS),
            total=draft["total"], family_name=family.name, family_address=family.address,
            language=family.language, issuer=issuer(),
            lines=[InvoiceLine(position=n, **line) for n, line in enumerate(draft["lines"])])
        if invoice.total == 0:
            invoice.status, invoice.paid_on = "paid", today
        db.add(invoice)
        db.flush()
        events.publish(db, "billing.invoice.issued", message_data(invoice))
        made.append(invoice)
    return made


def message_data(invoice: Invoice) -> dict:
    return {"family_id": invoice.family_id, "number": invoice.number, "total": invoice.total,
            "variable_symbol": money.variable_symbol(invoice.number), "due_on": invoice.due_on.isoformat(),
            "term": invoice.term_label, "bank_account": invoice.issuer["bank_account"],
            "invoice_id": invoice.id,
            "lines": [{"kind": x.kind, "amount": x.amount, "details": x.details} for x in invoice.lines]}


def paid_amount(db: Session, invoice_id: str):
    return db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.invoice_id == invoice_id, Payment.status == "matched"))


def settle(db: Session, invoice: Invoice) -> None:
    """Set paid or unpaid from the payments assigned to the invoice."""
    db.flush()
    if invoice.status == "cancelled":
        return
    if paid_amount(db, invoice.id) >= invoice.total:
        if invoice.status != "paid":
            invoice.status, invoice.paid_on = "paid", clock.today()
    else:
        invoice.status, invoice.paid_on = "issued", None
    update_block(db, invoice.family_id, clock.today())


def cancel(db: Session, invoice_id: str, reason: str) -> None:
    """A wrong invoice keeps its number and is marked cancelled; its items can be billed again."""
    lock(db)
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise not_found("invoice")
    if db.scalar(select(Payment.id).where(Payment.invoice_id == invoice.id).limit(1)):
        raise AppError("invoice_has_payment")
    invoice.status, invoice.cancel_reason, invoice.paid_on = "cancelled", reason, None
    update_block(db, invoice.family_id, clock.today())


def overdue(today: date):
    """The condition for the list of unpaid invoices: 30 days after the due date."""
    return (Invoice.status == "issued") & (Invoice.due_on <= today - timedelta(days=BLOCK_DAYS))


def update_block(db: Session, family_id: str, today: date) -> None:
    db.flush()
    family = db.get(Family, family_id)
    if not family:
        return
    blocked = db.scalar(select(Invoice.id).where(Invoice.family_id == family_id, overdue(today)).limit(1)) \
        is not None
    if blocked != family.blocked:
        family.blocked = blocked
        events.publish(db, "billing.family.blocked", {"family_id": family_id, "blocked": blocked})


def daily(db: Session, today: date) -> None:
    lock(db)
    for invoice in db.scalars(select(Invoice).where(
            Invoice.status == "issued", Invoice.reminder_sent_on.is_(None),
            Invoice.due_on <= today - timedelta(days=REMINDER_DAYS))):
        if db.get(Family, invoice.family_id):
            invoice.reminder_sent_on = today
            events.publish(db, "billing.reminder.due", message_data(invoice))
    for family_id in db.scalars(select(Invoice.family_id).distinct()).all():
        update_block(db, family_id, today)
    # Invoices are kept for ten full years; those of deleted families then go.
    for invoice in db.scalars(select(Invoice).where(Invoice.issued_on < add_years(date(today.year, 1, 1), -10))):
        if not db.get(Family, invoice.family_id):
            db.delete(invoice)
