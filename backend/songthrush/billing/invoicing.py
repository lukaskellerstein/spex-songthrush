"""Which charges of a family are not invoiced yet, what they cost, and the new invoice.

A course is charged once for each student, course and term: a changed time or length, or
coming back after stopping, makes no new charge. Only lines of invoices that are not
cancelled count. A saved invoice is never changed.

Rent is charged once for each rental and term, the deposit once, with the rental's first
term. Neither gets a discount.
"""

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from songthrush.billing import numbering
from songthrush.billing.models import (
    Invoice,
    InvoiceLine,
    MoneyBackPaid,
    Payer,
    PaymentAllocation,
    Price,
    SchoolDetails,
)
from songthrush.common import clock, events
from songthrush.common.fields import (
    BILLING_DEBT,
    DEPOSIT_CZK,
    MESSAGE_REQUESTED,
    RENT_CZK,
)

DUE = timedelta(days=14)
SIBLING_PERCENT = 90  # what every child but the one with the highest total pays
PRAGUE = ZoneInfo("Europe/Prague")
# Made up until the real ones are entered.
MADE_UP = {
    "name": "Hudební škola Songthrush (vymyšlené údaje)",
    "address": "Příkladná 1, 110 00 Praha",
    "company_number": "00000000",
    "bank_account": "000000-0000000000/0000",
}


def today() -> date:
    return datetime.fromtimestamp(clock.now(), PRAGUE).date()


def school_details(db: Session) -> dict[str, str]:
    row = db.get(SchoolDetails, 1)
    return {key: getattr(row, key) for key in MADE_UP} if row else dict(MADE_UP)


def crowns(hellers: int) -> int | float:
    return hellers // 100 if hellers % 100 == 0 else hellers / 100


def allocated(db: Session, invoice: Invoice) -> int:
    """What payments have paid of the invoice, in hellers."""
    query = select(func.sum(PaymentAllocation.hellers)).where(
        PaymentAllocation.invoice_id == invoice.id
    )
    return int(db.scalar(query) or 0)


def owed(db: Session, invoice: Invoice) -> int:
    """What the invoice still asks, in hellers."""
    if invoice.state != "sent":
        return 0
    return max(invoice.total * 100 - allocated(db, invoice), 0)


def tell_debt(db: Session, family_id: int) -> None:
    """Tell school the oldest due date of the family's unpaid invoices when it changed."""
    payer = db.get(Payer, family_id)
    if payer is None:
        return
    db.flush()
    query = select(Invoice).where(Invoice.family_id == family_id, Invoice.state == "sent")
    oldest = min((x.due_on for x in db.scalars(query) if owed(db, x) > 0), default=None)
    if oldest == payer.debt_told:
        return
    payer.debt_told = oldest
    data = {"family_id": family_id, "oldest_due": oldest.isoformat() if oldest else None}
    events.publish(db, BILLING_DEBT, data)


def part_term(price: int, left: int, lessons: int) -> int:
    """The term price for the lessons that are left, rounded down to whole CZK."""
    return price * left // lessons


def discounted(price: int, left: int, lessons: int, percent: int) -> int:
    return price * left * percent // (lessons * 100)


def lesson_value(price: int, lessons: int, percent: int) -> int:
    """What the family paid for one lesson, rounded down."""
    return price * percent // (lessons * 100)


def _course_of(data: dict[str, Any]) -> tuple[int, str, int, int]:
    return data["student_id"], data["key"], data["year"], data["term"]


def valid_lines(db: Session, family_id: int) -> list[InvoiceLine]:
    query = (
        select(InvoiceLine)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.family_id == family_id, Invoice.state != "cancelled")
        .order_by(InvoiceLine.id)
    )
    return list(db.scalars(query))


def new_courses(payer: Payer, lines: list[InvoiceLine]) -> list[dict[str, Any]]:
    billed = Counter(_course_of(line.data) for line in lines if line.kind == "course")
    found = []
    for course in payer.facts["courses"]:
        if billed[_course_of(course)] > 0:
            billed[_course_of(course)] -= 1
        elif course["left"] > 0:
            found.append(course)
    return found


def new_rentals(payer: Payer, lines: list[InvoiceLine]) -> list[dict[str, Any]]:
    billed = {_course_of(line.data) for line in lines if line.kind == "rent"}
    return [r for r in payer.facts.get("rentals", []) if _course_of(r) not in billed]


def _rent_lines(rentals: list[dict[str, Any]], earlier: list[InvoiceLine]) -> list[InvoiceLine]:
    deposited = {line.data["rental_id"] for line in earlier if line.kind == "deposit"}
    lines = []
    for rental in rentals:
        lines.append(InvoiceLine(kind="rent", amount=RENT_CZK, data=rental))
        if rental["first"] and rental["rental_id"] not in deposited:
            lines.append(InvoiceLine(kind="deposit", amount=DEPOSIT_CZK, data=rental))
    return lines


def _price(db: Session, course: dict[str, Any]) -> int | None:
    row = db.get(Price, (course["year"], course["item"]))
    return row.czk if row else None


def missing_prices(db: Session, payer: Payer) -> set[tuple[int, str]]:
    new = new_courses(payer, valid_lines(db, payer.family_id))
    return {(c["year"], c["item"]) for c in new if _price(db, c) is None}


def _course_lines(
    db: Session, new: list[dict[str, Any]], earlier: list[InvoiceLine]
) -> list[InvoiceLine]:
    """The course and discount lines of one term. The child with the highest total of the
    term, counting what is invoiced already, pays full price for the new charges."""
    totals: Counter[int] = Counter()
    for line in earlier:
        totals[line.data["student_id"]] += line.amount
    priced = []
    for course in new:
        price = _price(db, course)
        assert price is not None
        value = part_term(price, course["left"], course["lessons"])
        totals[course["student_id"]] += value
        priced.append((course, price, value))
    top = max(totals, key=lambda student: (totals[student], -student))

    lines = []
    for course, price, value in sorted(priced, key=lambda p: p[0]["student_id"]):
        percent = 100 if course["student_id"] == top else SIBLING_PERCENT
        data = {**course, "price": price, "percent": percent}
        lines.append(InvoiceLine(kind="course", amount=value, data=data))
        if percent < 100:
            net = discounted(price, course["left"], course["lessons"], percent)
            lines.append(InvoiceLine(kind="discount", amount=net - value, data=data))
    return lines


def open_money_back(
    db: Session, payer: Payer, lines: list[InvoiceLine]
) -> list[tuple[dict[str, Any], int]]:
    """Money back that is neither on an invoice nor paid by bank, with its value. Lessons
    that were not invoiced here have no value."""
    done = {
        (line.data["lesson_id"], line.data["student_id"])
        for line in lines
        if line.kind == "money_back"
    }
    by_bank = select(MoneyBackPaid).where(MoneyBackPaid.family_id == payer.family_id)
    done |= {(row.lesson_id, row.student_id) for row in db.scalars(by_bank)}
    paid: dict[tuple[int, str, int, int], dict[str, Any]] = {}
    for line in lines:
        if line.kind == "course":
            paid.setdefault(_course_of(line.data), line.data)
    found = []
    for lesson in payer.facts["money_back"]:
        course = paid.get(_course_of(lesson))
        if (lesson["lesson_id"], lesson["student_id"]) in done or course is None:
            continue
        if lesson["date"] < course["starts"]:
            continue
        value = lesson_value(course["price"], course["lessons"], course["percent"])
        if value > 0:
            found.append((lesson, value))
    return found


def _money_back_lines(
    db: Session, payer: Payer, lines: list[InvoiceLine], room: int
) -> list[InvoiceLine]:
    """Money back as far as the invoice does not go below zero. The rest waits."""
    found = []
    for lesson, value in open_money_back(db, payer, lines):
        if value <= room:
            room -= value
            found.append(InvoiceLine(kind="money_back", amount=-value, data=lesson))
    return found


def _issue(db: Session, payer: Payer, year: int, term: int, lines: list[InvoiceLine]) -> None:
    earlier = db.scalar(
        select(Invoice.id)
        .where(
            Invoice.family_id == payer.family_id,
            Invoice.year == year,
            Invoice.term == term,
            Invoice.state != "cancelled",
        )
        .limit(1)
    )
    issued = today()
    invoice = Invoice(
        number=numbering.take(db, issued.year),
        family_id=payer.family_id,
        account_id=payer.account_id,
        family=payer.name,
        year=year,
        term=term,
        kind="term" if earlier is None else "further",
        state="sent",
        issued_on=issued,
        due_on=issued + DUE,
        total=sum(line.amount for line in lines),
        school=school_details(db),
    )
    db.add(invoice)
    db.flush()
    for line in lines:
        line.invoice_id = invoice.id
        db.add(line)
    db.flush()
    data = {
        "number": invoice.number,
        "amount": invoice.total,
        "due_date": invoice.due_on.isoformat(),
    }
    message = {"kind": "invoice", "account_id": payer.account_id, "data": data}
    events.publish(db, MESSAGE_REQUESTED, message)


def reconcile(db: Session, family_id: int) -> None:
    """Invoice what is new, one invoice for each term. A term with a missing price waits.
    Callers commit."""
    payer = db.scalar(select(Payer).where(Payer.family_id == family_id).with_for_update())
    if payer is None:
        return
    lines = valid_lines(db, family_id)
    new = new_courses(payer, lines)
    rentals = new_rentals(payer, lines)
    for year, term in sorted({(c["year"], c["term"]) for c in new + rentals}):
        wanted = [c for c in new if (c["year"], c["term"]) == (year, term)]
        if any(_price(db, c) is None for c in wanted):
            continue
        lines = valid_lines(db, family_id)
        earlier = [
            x
            for x in lines
            if x.kind == "course" and (x.data["year"], x.data["term"]) == (year, term)
        ]
        added = _course_lines(db, wanted, earlier) if wanted else []
        rented = [r for r in rentals if (r["year"], r["term"]) == (year, term)]
        added += _rent_lines(rented, lines)
        added += _money_back_lines(db, payer, lines, sum(line.amount for line in added))
        _issue(db, payer, year, term, added)
    tell_debt(db, family_id)


def on_facts(db: Session, event_id: str, facts: dict[str, Any]) -> None:
    """School's news of a family: its courses and rentals in invoiced terms, its returned
    instruments and its money back."""
    db.merge(
        Payer(
            family_id=facts["family_id"],
            account_id=facts["account_id"],
            name=facts["name"],
            language=facts["language"],
            facts={
                **{key: facts[key] for key in ("courses", "money_back", "sent", "gone")},
                **{key: facts.get(key, []) for key in ("rentals", "returns")},
            },
        )
    )
    db.flush()
    reconcile(db, facts["family_id"])
