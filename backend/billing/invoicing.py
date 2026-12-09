"""What a family owes: drafts, numbering, issuing, extra invoices and corrections."""

import base64
import os
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from billing import handlers, pdf
from billing.models import (
    Charge,
    Counter,
    Credit,
    Family,
    Invoice,
    Line,
    PayBack,
    Place,
    Price,
    Term,
)
from common import clock
from common.events import publish
from common.settings import public_url
from common.web import fail

DUE_DAYS = 14
DRAFT_DAYS_BEFORE_TERM = 14
SIBLING_PERCENT = 10
# From this term on: 15 %, and rent is discounted too (spec 012 D14).
NEW_SIBLING_PERCENT = 15
NEW_SIBLING_FROM = date(2027, 2, 1)
OPEN = ("issued", "paid")

# Filled in by payments: money already paid on a cancelled invoice goes back.
ON_CANCEL: list = []


class PriceMissing(Exception):
    pass


def issuer() -> dict[str, str]:
    """Made-up values. The owners set their own before real use."""
    return {
        "name": os.environ.get("SCHOOL_NAME", "Songthrush (vzorová škola)"),
        "id_number": os.environ.get("SCHOOL_ID_NUMBER", "00000000"),
        "address": os.environ.get("SCHOOL_ADDRESS", "Vzorová 1, 602 00 Brno"),
        "bank_account": os.environ.get("SCHOOL_BANK_ACCOUNT", "000000-0000000000/0000"),
    }


# --- amounts -------------------------------------------------------------------------------


def price_of(session: Session, place: Place) -> int:
    amount = session.scalar(
        select(Price.amount).where(
            Price.year_id == place.year_id, Price.price_group == place.price_group,
            Price.minutes == place.minutes,
        )
    )
    if amount is None:
        raise PriceMissing(f"{place.course_cs}, {place.minutes} min")
    return amount


def course_amount(price: int, lessons: int, total_lessons: int) -> int:
    """One lesson is the price divided by the lessons of the term; whole CZK, rounded down."""
    return price * lessons // total_lessons if total_lessons else 0


def lesson_value(price: int, total_lessons: int) -> int:
    return price // total_lessons if total_lessons else 0


def sibling_percent(term_start: date) -> int:
    return NEW_SIBLING_PERCENT if term_start >= NEW_SIBLING_FROM else SIBLING_PERCENT


def discount_of(amount: int, percent: int = SIBLING_PERCENT) -> int:
    """The discounted price rounds down, so the discount is what is left over."""
    return amount - amount * (100 - percent) // 100


# --- what is not on an invoice yet ---------------------------------------------------------


def billed(session: Session, family_id: str, also_cancelled: bool = False) -> set[str]:
    query = (
        select(Line.source_id)
        .join(Invoice, Invoice.id == Line.invoice_id)
        .where(Invoice.family_id == family_id, Line.source_id.is_not(None))
    )
    if not also_cancelled:
        query = query.where(Invoice.status != "cancelled")
    return {s for s in session.scalars(query) if s}


def term_places(session: Session, family_id: str, term_id: str) -> list[Place]:
    query = select(Place).where(
        Place.family_id == family_id, Place.term_id == term_id, Place.lessons > 0,
        Place.status.in_(["active", "ended"]),
    )
    return list(session.scalars(query.order_by(Place.student_name, Place.id)))


def open_credits(session: Session, family_id: str) -> list[Credit]:
    query = select(Credit).where(
        Credit.family_id == family_id, Credit.invoice_id.is_(None), Credit.paid_out.is_(False)
    )
    return list(session.scalars(query.order_by(Credit.lesson_date, Credit.id)))


def credit_amount(session: Session, credit: Credit) -> int:
    if credit.kind == "manual":
        return credit.amount or 0
    place = session.get(Place, credit.place_id)
    if place is None:
        raise PriceMissing("místo k vrácené lekci chybí")
    return lesson_value(price_of(session, place), place.total_lessons)


def credit_texts(session: Session, credit: Credit) -> tuple[str, str]:
    if credit.kind == "manual":
        return f"Vratka: {credit.reason}", f"Money back: {credit.reason}"
    place = session.get_one(Place, credit.place_id)
    day = credit.lesson_date
    assert day
    return (
        f"Vrácení za lekci {day.day}. {day.month}. {day.year}, {place.course_cs}, "
        f"{place.student_name}",
        f"Money back for the lesson of {day.day}/{day.month}/{day.year}, {place.course_en}, "
        f"{place.student_name}",
    )


def positive_lines(session: Session, family_id: str, term_id: str) -> list[dict[str, Any]]:
    done = billed(session, family_id)
    term_start = session.scalar(select(Term.start).where(Term.id == term_id))
    percent = sibling_percent(term_start) if term_start else SIBLING_PERCENT
    places = term_places(session, family_id, term_id)
    amounts = {
        p.id: course_amount(price_of(session, p), p.lessons, p.total_lessons) for p in places
    }
    totals: dict[str, int] = {}
    for place in places:
        totals[place.student_id] = totals.get(place.student_id, 0) + amounts[place.id]
    # The child with the highest total pays in full; a tie goes to one of them, always the same.
    full_price = min(totals, key=lambda s: (-totals[s], s)) if totals else None
    full_name = next((p.student_name for p in places if p.student_id == full_price), None)
    lines: list[dict[str, Any]] = []
    for place in places:
        if place.id in done:
            continue
        part = f" ({place.lessons}/{place.total_lessons})" if (
            place.lessons < place.total_lessons) else ""
        lines.append({
            "kind": "course", "source_id": place.id, "amount": amounts[place.id],
            "text_cs": f"{place.course_cs}, {place.minutes} min, {place.student_name}{part}",
            "text_en": f"{place.course_en}, {place.minutes} min, {place.student_name}{part}",
        })
        if place.student_id != full_price:
            lines.append({
                "kind": "discount", "source_id": None,
                "amount": -discount_of(amounts[place.id], percent),
                "text_cs": f"Sourozenecká sleva {percent} %, {place.student_name}",
                "text_en": f"Sibling discount {percent} %, {place.student_name}",
            })
    charges = select(Charge).where(Charge.family_id == family_id, Charge.term_id == term_id)
    names = {"rent": ("Půjčovné", "Instrument rent"), "deposit": ("Kauce", "Deposit")}
    for charge in session.scalars(charges.order_by(Charge.student_name, Charge.kind.desc())):
        if charge.id not in done:
            cs, en = names[charge.kind]
            lines.append({
                "kind": charge.kind, "source_id": charge.id, "amount": charge.amount,
                "text_cs": f"{cs}, nástroj {charge.instrument_number}, {charge.student_name}",
                "text_en": f"{en}, instrument {charge.instrument_number}, {charge.student_name}",
            })
            # Rent follows the child: a child after the first gets the discount on it too.
            if (charge.kind == "rent" and percent == NEW_SIBLING_PERCENT
                    and full_name and charge.student_name != full_name):
                lines.append({
                    "kind": "discount", "source_id": None,
                    "amount": -discount_of(charge.amount, percent),
                    "text_cs": (
                        f"Sourozenecká sleva {percent} % z půjčovného, {charge.student_name}"),
                    "text_en": f"Sibling discount {percent} % on rent, {charge.student_name}",
                })
    return lines


# --- drafts --------------------------------------------------------------------------------


def term_invoice(session: Session, family_id: str, term_id: str) -> Invoice | None:
    return session.scalar(
        select(Invoice).where(
            Invoice.family_id == family_id, Invoice.term_id == term_id, Invoice.kind == "term",
            Invoice.status.in_(OPEN),
        )
    )


def delete_draft(session: Session, invoice: Invoice) -> None:
    for credit in session.scalars(select(Credit).where(Credit.invoice_id == invoice.id)):
        credit.invoice_id = None
    for line in lines_of(session, invoice.id):
        session.delete(line)
    session.delete(invoice)
    session.flush()


def drop_drafts(session: Session, family_id: str, term_id: str) -> None:
    query = select(Invoice).where(
        Invoice.family_id == family_id, Invoice.term_id == term_id, Invoice.status == "draft"
    )
    for invoice in session.scalars(query).all():
        delete_draft(session, invoice)


def lines_of(session: Session, invoice_id: str) -> list[Line]:
    query = select(Line).where(Line.invoice_id == invoice_id).order_by(Line.position)
    return list(session.scalars(query))


def customer_of(family: Family) -> dict[str, Any]:
    return {
        "name": family.name,
        "language": family.language,
        "parents": [{"name": p["name"], "email": p["email"]} for p in family.parents],
    }


def make_draft(session: Session, family: Family, term_id: str) -> Invoice | None:
    """None when the family has nothing new to pay for the term."""
    drop_drafts(session, family.id, term_id)
    lines = positive_lines(session, family.id, term_id)
    if not lines:
        return None
    invoice = Invoice(
        family_id=family.id, term_id=term_id, status="draft",
        kind="extra" if term_invoice(session, family.id, term_id) else "term",
        customer=customer_of(family),
    )
    session.add(invoice)
    session.flush()
    to_pay = sum(x["amount"] for x in lines)
    back = 0
    for credit in open_credits(session, family.id):
        amount = credit_amount(session, credit)
        cs, en = credit_texts(session, credit)
        lines.append({"kind": "credit", "source_id": credit.id, "amount": -amount,
                      "text_cs": cs, "text_en": en})
        credit.invoice_id = invoice.id
        back += amount
    if back > to_pay:
        lines.append({
            "kind": "remainder", "source_id": None, "amount": back - to_pay,
            "text_cs": "Zbytek vratky pošleme převodem",
            "text_en": "We will send the rest of the money back by bank",
        })
    for position, line in enumerate(lines):
        session.add(Line(invoice_id=invoice.id, position=position, **line))
    invoice.total = sum(x["amount"] for x in lines)
    session.flush()
    return invoice


def create_drafts(session: Session, term_id: str) -> dict[str, Any]:
    made, problems = 0, []
    for family in session.scalars(select(Family).order_by(Family.name)).all():
        try:
            with session.begin_nested():
                made += make_draft(session, family, term_id) is not None
        except PriceMissing as missing:
            problems.append(f"{family.name}: chybí cena ({missing})")
    return {"drafts": made, "problems": problems}


# --- issuing -------------------------------------------------------------------------------


def next_number(session: Session, series: str, year: int) -> str:
    """One statement locks the counter until the transaction ends, so a failure leaves no gap
    and two at once cannot get the same number."""
    dialect = postgresql if session.get_bind().dialect.name == "postgresql" else sqlite
    statement = dialect.insert(Counter).values(series=series, year=year, value=1)
    statement = statement.on_conflict_do_update(
        index_elements=["series", "year"], set_={"value": Counter.value + 1}
    )
    value = session.execute(statement.returning(Counter.value)).scalar_one()
    prefix = "S" if series == "S" else ""
    return f"{prefix}{year}-{value:04d}"


def variable_symbol(number: str) -> str:
    return number.replace("-", "")


def email_family(
    session: Session, invoice: Invoice, template: str, params: dict[str, Any],
    attach: bool = True, correction: bool = False,
) -> None:
    """Invoices, reminders and corrections always go: they are not the family's choice."""
    attachments = []
    if attach:
        content = pdf.render(invoice, lines_of(session, invoice.id),
                             invoice.customer["language"], correction)
        name = invoice.correction_number if correction else invoice.number
        attachments.append({"name": f"{name}.pdf",
                            "content": base64.b64encode(content).decode()})
    for parent in invoice.customer["parents"]:
        if not parent["email"]:
            continue  # the family's data was deleted
        publish(session, "email.requested", {
            "to": parent["email"], "language": invoice.customer["language"],
            "template": template, "params": params, "family_id": invoice.family_id,
            "attachments": attachments,
        })


def invoice_params(session: Session, invoice: Invoice) -> dict[str, Any]:
    assert invoice.number and invoice.due_on and invoice.issuer
    return {
        "number": invoice.number, "total": invoice.total, "due": str(invoice.due_on),
        "vs": variable_symbol(invoice.number), "account": invoice.issuer["bank_account"],
        "url": public_url(),
    }


def issue(session: Session, invoice_id: str) -> Invoice | None:
    """Number and send one draft. None if somebody else has just done it."""
    claimed = session.execute(
        update(Invoice).where(Invoice.id == invoice_id, Invoice.status == "draft")
        .values(status="issued").returning(Invoice.id)
    ).scalar()
    if claimed is None:
        return None
    invoice = session.get_one(Invoice, invoice_id)
    session.refresh(invoice)
    if invoice.kind == "term" and session.scalar(
        select(Invoice.id).where(
            Invoice.family_id == invoice.family_id, Invoice.term_id == invoice.term_id,
            Invoice.kind == "term", Invoice.status.in_(OPEN), Invoice.id != invoice.id,
        )
    ):
        raise fail("already_invoiced")
    today = clock.today()
    invoice.number = next_number(session, "F", today.year)
    invoice.issued_on, invoice.due_on = today, today + timedelta(days=DUE_DAYS)
    invoice.issuer = issuer()
    family = session.get(Family, invoice.family_id)
    if family:
        invoice.customer = customer_of(family)
    if invoice.total == 0:
        invoice.status, invoice.paid_on = "paid", today
    for line in lines_of(session, invoice.id):
        if line.kind == "remainder":
            session.add(PayBack(
                family_id=invoice.family_id, family_name=invoice.customer["name"],
                amount=line.amount, invoice_id=invoice.id, created_on=today,
                reason=f"Zbytek vratky z faktury {invoice.number}",
            ))
    session.flush()
    email_family(session, invoice, "invoice", invoice_params(session, invoice))
    return invoice


def move_to_pay_back(session: Session, family_id: str, name: str, why: str) -> None:
    """Money back that no invoice can take is paid out by bank."""
    for credit in open_credits(session, family_id):
        amount = credit_amount(session, credit)
        cs, _ = credit_texts(session, credit)
        credit.paid_out = True
        if amount > 0:
            session.add(PayBack(
                family_id=family_id, family_name=name, amount=amount, created_on=clock.today(),
                reason=f"{cs} ({why})",
            ))


def pay_out_without_next_invoice(session: Session, term_id: str) -> None:
    for family in session.scalars(select(Family)).all():
        has_invoice = session.scalar(
            select(Invoice.id).where(
                Invoice.family_id == family.id, Invoice.term_id == term_id,
                Invoice.status != "cancelled",
            )
        )
        if has_invoice or term_places(session, family.id, term_id):
            continue
        try:
            move_to_pay_back(session, family.id, family.name, "žádná další faktura")
        except PriceMissing:
            continue


def new_charge(session: Session, family_id: str, term_id: str) -> None:
    """A place or rental that appears after the term invoice gets an extra invoice at once."""
    term = session.get(Term, term_id)
    family = session.get(Family, family_id)
    if term is None or family is None or term.end < clock.today():
        return
    if term_invoice(session, family_id, term_id) is None:
        has_draft = session.scalar(
            select(Invoice.id).where(
                Invoice.family_id == family_id, Invoice.term_id == term_id,
                Invoice.status == "draft",
            )
        )
        if has_draft:
            make_draft(session, family, term_id)
        return
    # Only something never invoiced before: after a correction the office decides.
    seen = billed(session, family_id, also_cancelled=True)
    new = [p.id for p in term_places(session, family_id, term_id) if p.id not in seen]
    new += [
        c for c in session.scalars(
            select(Charge.id).where(Charge.family_id == family_id, Charge.term_id == term_id)
        ) if c not in seen
    ]
    if not new:
        return
    try:
        draft = make_draft(session, family, term_id)
    except PriceMissing:
        return
    if draft:
        issue(session, draft.id)


handlers.ON_NEW_CHARGE.append(new_charge)


def drafts_two_weeks_before(session: Session) -> None:
    """Daily: prepare the drafts of a term two weeks before it starts. The office sends."""
    today = clock.today()
    for term in session.scalars(select(Term)).all():
        if not term.start - timedelta(days=DRAFT_DAYS_BEFORE_TERM) <= today < term.start:
            continue
        exists = session.scalar(select(Invoice.id).where(Invoice.term_id == term.id).limit(1))
        if not exists:
            create_drafts(session, term.id)


def cancel(session: Session, invoice: Invoice) -> None:
    """The invoice stays on record; a numbered correction document takes it back."""
    if invoice.status not in OPEN:
        raise fail("wrong_state")
    backs = session.scalars(select(PayBack).where(PayBack.invoice_id == invoice.id)).all()
    if any(b.paid_on for b in backs):
        raise fail("pay_back_already_paid")
    for back in backs:
        session.delete(back)
    today = clock.today()
    paid_before = invoice.status == "paid" and invoice.total > 0
    invoice.status, invoice.cancelled_on = "cancelled", today
    invoice.correction_number = next_number(session, "S", today.year)
    for credit in session.scalars(select(Credit).where(Credit.invoice_id == invoice.id)):
        credit.invoice_id = None
    session.flush()
    for hook in ON_CANCEL:
        hook(session, invoice, paid_before)
    email_family(session, invoice, "correction", {
        "number": invoice.number, "correction": invoice.correction_number,
    }, correction=True)
