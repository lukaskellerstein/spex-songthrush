"""Term invoices, gapless numbers, reminders and the unpaid list."""
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from . import money
from .models import (Counter, Enrolment, Family, Instrument, Invoice, Line, Payment, Price, Refund, Rental, Term)

DUE_DAYS, REMIND_DAYS, BLOCK_DAYS = 14, 7, 30
# Terms starting on or after this day: 15 % sibling discount that also covers instrument rent.
# Earlier terms keep 10 % on courses only, even for an invoice written later.
SIBLING_15_FROM = date(2027, 2, 1)
PRICE_CODES = ("individual_30", "individual_45", "individual_60", "theory", "songbirds", "ensemble", "rent",
               "deposit")


def lock(s) -> None:
    s.execute(text("SELECT pg_advisory_xact_lock(2)"))


def set_prices(s, year_id: str, prices: dict[str, int]) -> None:
    for code, amount in prices.items():
        if not code or len(code) > 30 or not 0 <= amount <= 1_000_000:
            raise ApiError("invalid", fields="price")
        s.execute(insert(Price).values(year_id=year_id, code=code, amount=amount)
                  .on_conflict_do_update(index_elements=["year_id", "code"], set_={"amount": amount}))


def prices(s, year_id: str) -> dict[str, int]:
    return {p.code: p.amount for p in s.scalars(select(Price).where(Price.year_id == year_id))}


def _price(table: dict, code: str) -> int:
    if code not in table:
        raise ApiError("price_missing", code=code)
    return table[code]


def get_term(s, term_id: str) -> Term:
    term = s.get(Term, term_id)
    if term is None:
        raise not_found()
    return term


def term_label(term: Term) -> str:
    return f"{term.year_name} / {term.number}"


def _lines_of(s, family_id: str, term_id: str, kind: str) -> list[Line]:
    return list(s.scalars(select(Line).join(Invoice).where(
        Invoice.family_id == family_id, Line.term_id == term_id, Line.kind == kind)))


def pending_lines(s, family_id: str, term: Term) -> list[Line]:
    """What this family has not yet been invoiced for in this term."""
    table = prices(s, term.year_id)
    new: list[Line] = []
    invoiced = {x.ref: x for x in _lines_of(s, family_id, term.id, "course")}
    totals: dict[str, int] = {}
    enrolments = s.scalars(select(Enrolment).where(Enrolment.family_id == family_id, Enrolment.term_id == term.id)
                           .order_by(Enrolment.student_name, Enrolment.id))
    for e in enrolments:
        if e.id in invoiced:
            totals[e.student_id] = totals.get(e.student_id, 0) + invoiced[e.id].amount
            continue
        if e.status not in ("active", "ended") or e.billable_lessons <= 0:
            continue
        price = _price(table, e.price_code)
        amount = money.part_price(price, e.billable_lessons, e.total_lessons)
        part = "" if e.billable_lessons == e.total_lessons else f" ({e.billable_lessons}/{e.total_lessons})"
        new.append(Line(kind="course", ref=e.id, term_id=term.id, amount=amount, term_price=price,
                        total_lessons=e.total_lessons,
                        text_cs=f"{e.student_name}: {e.course_name_cs}{part}",
                        text_en=f"{e.student_name}: {e.course_name_en}{part}"))
        totals[e.student_id] = totals.get(e.student_id, 0) + amount
    s.flush()
    rentals = {r.id: r for r in s.scalars(select(Rental).where(Rental.family_id == family_id))}
    replaced = {r.replaces_id for r in rentals.values() if r.replaces_id}
    charged = {x.ref for x in _lines_of(s, family_id, term.id, "rent")}
    for rental in rentals.values():
        if rental.id in replaced:
            continue  # its successor stands for it
        start = get_term(s, rental.from_term_id)
        held = (start.starts <= term.starts and rental.started <= term.ends
                and (rental.returned_on is None or rental.returned_on >= term.starts))
        if not held:
            continue
        number = s.get(Instrument, rental.instrument_id).number
        chain, link = set(), rental
        while link:
            chain.add(link.id)
            link = rentals.get(link.replaces_id)
        if not chain & charged:
            new.append(Line(kind="rent", ref=rental.id, term_id=term.id, amount=_price(table, "rent"),
                            text_cs=f"{rental.student_name}: pronájem nástroje {number}",
                            text_en=f"{rental.student_name}: instrument rent {number}"))
        if rental.deposit_invoice_id is None and rental.returned_on is None:
            new.append(Line(kind="deposit", ref=rental.id, term_id=term.id, amount=_price(table, "deposit"),
                            text_cs=f"Vratná záloha za nástroj {number}",
                            text_en=f"Refundable deposit for instrument {number}"))
    _sibling_discount(s, family_id, term, new, totals, rentals)
    return new


def _sibling_discount(s, family_id: str, term: Term, new: list[Line], totals: dict[str, int],
                      rentals: dict[str, Rental]) -> None:
    """Add what the family is still owed as sibling discount for this term, by the rule of the term."""
    later = term.starts >= SIBLING_15_FROM
    percent, kinds = (15, ("course", "rent")) if later else (10, ("course",))
    if not any(x.kind in kinds for x in new):
        return
    if later:  # rent is part of the child's total, invoiced earlier or now
        for line in _lines_of(s, family_id, term.id, "rent") + [x for x in new if x.kind == "rent"]:
            student = rentals[line.ref].student_id
            totals[student] = totals.get(student, 0) + line.amount
    granted = -sum(x.amount for x in _lines_of(s, family_id, term.id, "discount"))
    owed = money.sibling_discount(totals, percent) - granted
    if owed > 0:
        new.append(Line(kind="discount", term_id=term.id, amount=-owed,
                        text_cs=f"Sourozenecká sleva {percent} %", text_en=f"Sibling discount {percent} %"))


def pending_refunds(s, family_id: str | None = None) -> list[Refund]:
    s.flush()
    query = select(Refund).where(Refund.invoice_id.is_(None), Refund.paid_by_hand_on.is_(None))
    if family_id:
        query = query.where(Refund.family_id == family_id)
    return list(s.scalars(query.order_by(Refund.date)))


def refund_amount(s, refund: Refund) -> int | None:
    """Term price divided by the lessons of the course, as the family was charged."""
    line = s.scalar(select(Line).where(Line.kind == "course", Line.ref == refund.enrolment_id).limit(1))
    if line:
        return money.lesson_value(line.term_price, line.total_lessons)
    e = s.get(Enrolment, refund.enrolment_id)
    price = prices(s, e.year_id).get(e.price_code) if e else None
    return money.lesson_value(price, e.total_lessons) if price is not None and e.total_lessons else None


def _refund_lines(s, family_id: str, term: Term, room: int) -> list[tuple[Line, Refund]]:
    """Money back from earlier lessons, as much as fits; the rest waits for the next invoice."""
    out = []
    for refund in pending_refunds(s, family_id):
        amount = refund_amount(s, refund)
        if amount is None or amount > room:
            continue
        room -= amount
        name = (e := s.get(Enrolment, refund.enrolment_id)) and e.student_name or ""
        day = f"{refund.date.day}. {refund.date.month}. {refund.date.year}"
        out.append((Line(kind="refund", ref=refund.enrolment_id, term_id=term.id, amount=-amount,
                         text_cs=f"{name}: vrácení za zrušenou lekci {day}",
                         text_en=f"{name}: money back for the cancelled lesson of {day}"), refund))
    return out


def _families_in(s, term: Term) -> list[Family]:
    ids = set(s.scalars(select(Enrolment.family_id).where(Enrolment.term_id == term.id)))
    ids |= set(s.scalars(select(Rental.family_id)))
    return list(s.scalars(select(Family).where(Family.id.in_(ids)).order_by(Family.name, Family.id)))


def preview(s, term_id: str) -> list[dict]:
    term = get_term(s, term_id)
    out = []
    for family in _families_in(s, term):
        lines = pending_lines(s, family.id, term)
        if lines:
            lines += [line for line, _ in _refund_lines(s, family.id, term, sum(x.amount for x in lines))]
            out.append({"family_id": family.id, "family_name": family.name, "total": sum(x.amount for x in lines),
                        "lines": [{"text": x.text_cs, "amount": x.amount} for x in lines]})
    return out


def _next_number(s, year: int) -> int:
    s.execute(insert(Counter).values(year=year, last=0).on_conflict_do_nothing())
    counter = s.get(Counter, year, with_for_update=True, populate_existing=True)
    counter.last += 1
    return counter.last


def send(s, term_id: str) -> int:
    """One invoice per family with anything new. Rolled back as a whole, so numbers have no gaps."""
    lock(s)
    term = get_term(s, term_id)
    today, count = clock.today(), 0
    for family in _families_in(s, term):
        lines = pending_lines(s, family.id, term)
        if not lines:
            continue
        refunds = _refund_lines(s, family.id, term, sum(x.amount for x in lines))
        lines += [line for line, _ in refunds]
        total = sum(x.amount for x in lines)
        seq = _next_number(s, today.year)
        invoice = Invoice(number=f"{today.year}-{seq:04d}", year=today.year, seq=seq, family_id=family.id,
                          family_name=family.name, family_email=family.email, language=family.language,
                          term_id=term.id, term_label=term_label(term), issued=today,
                          due=today + timedelta(DUE_DAYS), total=total, paid_on=today if total <= 0 else None)
        s.add(invoice)
        s.flush()
        for line in lines:
            line.invoice_id = invoice.id
            s.add(line)
            if line.kind == "deposit":
                s.get(Rental, line.ref).deposit_invoice_id = invoice.id
        for _, refund in refunds:
            refund.invoice_id = invoice.id
        s.flush()
        emit(s, "invoice.sent", message_of(invoice))
        count += 1
    return count


def variable_symbol(invoice: Invoice) -> str:
    return invoice.number.replace("-", "")


def message_of(invoice: Invoice) -> dict:
    return {"family_id": invoice.family_id, "email": invoice.family_email, "language": invoice.language,
            "number": invoice.number, "total": invoice.total, "due": invoice.due, "vs": variable_symbol(invoice)}


def outstanding(s, invoice: Invoice) -> int:
    s.flush()
    if invoice.paid_on:
        return 0
    got = s.scalars(select(Payment.amount).where(Payment.invoice_id == invoice.id, Payment.status == "matched"))
    return max(0, invoice.total - int(sum(float(a) for a in got)))


def _overdue(s, days: int) -> list[Invoice]:
    s.flush()
    return list(s.scalars(select(Invoice).where(Invoice.paid_on.is_(None),
                                                Invoice.due <= clock.today() - timedelta(days))
                          .order_by(Invoice.due, Invoice.number)))


def long_unpaid(s) -> list[Invoice]:
    return _overdue(s, BLOCK_DAYS)


def update_blocks(s) -> None:
    """A family 30 days late cannot book make-up lessons until it pays."""
    late = {i.family_id for i in long_unpaid(s)}
    for family in s.scalars(select(Family)):
        if family.blocked != (family.id in late):
            family.blocked = family.id in late
            emit(s, "family.block_changed", {"family_id": family.id, "blocked": family.blocked})


def chase(s) -> None:
    """Daily: one reminder 7 days after the due date, then the block at 30."""
    lock(s)
    for invoice in _overdue(s, REMIND_DAYS):
        if invoice.reminded_on is None:
            invoice.reminded_on = clock.today()
            emit(s, "invoice.reminder", {**message_of(invoice), "total": outstanding(s, invoice)})
    update_blocks(s)


def count_unpaid(s) -> tuple[int, int]:
    rows = list(s.scalars(select(Invoice).where(Invoice.paid_on.is_(None))))
    return len(rows), sum(outstanding(s, i) for i in rows)
