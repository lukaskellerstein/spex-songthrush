from datetime import timedelta

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.auth import User, director_only, office_only, parent_only
from st_common.db import get_db
from st_common.errors import AppError, not_found

from . import cards, invoicing, money, pay, payments, summer
from .models import (CardSession, Child, Enrolment, Family, Instrument, Invoice, InvoiceLine, MonthClose, Payment, Price,
                     Rate, RefundPaid, Rental, SummerBooking, SummerCourse, Teacher, Term)

router = APIRouter()
DB = Depends(get_db, scope="function")
Office = Depends(office_only)
Director = Depends(director_only)
Parent = Depends(parent_only)
MAX_FILE = 2 * 1024 * 1024


def get(db: Session, model, id: str):
    item = db.get(model, id)
    if item is None:
        raise not_found(model.__name__.lower())
    return item


def invoice_view(db: Session, x: Invoice, lines: bool = False) -> dict:
    data = {"id": x.id, "number": x.number, "variable_symbol": money.variable_symbol(x.number),
            "family_id": x.family_id, "family_name": x.family_name, "term": x.term_label,
            "issued_on": x.issued_on.isoformat(), "due_on": x.due_on.isoformat(), "total": x.total,
            "status": x.status, "paid_on": x.paid_on and x.paid_on.isoformat(),
            "remaining": payments.unpaid_remainder(db, x) if x.status == "issued" else 0,
            "overdue": x.status == "issued" and (clock.today() - x.due_on).days >= invoicing.BLOCK_DAYS}
    if lines:
        data |= {"address": x.family_address, "issuer": x.issuer, "cancel_reason": x.cancel_reason,
                 "lines": [{"kind": l.kind, "amount": l.amount, "details": l.details} for l in x.lines]}
    return data


def deposit_paid(db: Session, r: Rental) -> bool:
    return db.scalar(select(InvoiceLine.id).join(Invoice, InvoiceLine.invoice_id == Invoice.id).where(
        InvoiceLine.rental_id == r.id, InvoiceLine.kind == "deposit", Invoice.status == "paid").limit(1)
    ) is not None


def rental_view(db: Session, r: Rental) -> dict:
    return {"deposit_paid": deposit_paid(db, r),"id": r.id, "instrument_id": r.instrument_id, "number": r.instrument.number,
            "kind": r.instrument.kind, "size": r.instrument.size, "family_id": r.family_id,
            "child_id": r.child_id, "child": r.child_name, "rented_on": r.rented_on.isoformat(),
            "returned_on": r.returned_on and r.returned_on.isoformat(),
            "return_condition": r.return_condition, "return_note": r.return_note,
            "deposit_returned_on": r.deposit_returned_on and r.deposit_returned_on.isoformat()}


# --- prices and pay -------------------------------------------------------------------------

class Prices(BaseModel):
    school_year: str = Field(pattern=r"^\d{4}/\d{2}$")
    amounts: dict[str, int]


class RateBody(BaseModel):
    individual: int = Field(ge=0, le=100_000)
    group: int = Field(ge=0, le=100_000)


@router.get("/public/prices")
def public_prices(db: Session = DB) -> dict:
    today = clock.today()
    term = db.scalar(select(Term).where(Term.end_date >= today).order_by(Term.start_date).limit(1))
    return {"school_year": term and term.school_year,
            "prices": invoicing.prices(db, term.school_year) if term else {}}


@router.get("/office/prices")
def all_prices(user: User = Office, db: Session = DB) -> dict:
    result: dict[str, dict] = {}
    for p in db.scalars(select(Price).order_by(Price.school_year)):
        result.setdefault(p.school_year, {})[p.code] = p.amount
    return {"codes": money.PRICE_CODES, "years": result,
            "school_years": sorted({t.school_year for t in db.scalars(select(Term))} | set(result))}


@router.put("/director/prices")
def set_prices(body: Prices, user: User = Director, db: Session = DB) -> dict:
    for code, amount in body.amounts.items():
        if code not in money.PRICE_CODES or not 0 <= amount <= 1_000_000:
            raise AppError("bad_price", 422)
        item = db.get(Price, (body.school_year, code))
        if item:
            item.amount = amount
        else:
            db.add(Price(school_year=body.school_year, code=code, amount=amount))
    return {}


@router.get("/director/rates")
def rates(user: User = Director, db: Session = DB) -> list:
    known = {r.teacher_id: r for r in db.scalars(select(Rate))}
    return [{"teacher_id": t.id, "teacher": t.name, "active": t.active,
             "individual": known[t.id].individual if t.id in known else None,
             "group": known[t.id].group if t.id in known else None}
            for t in db.scalars(select(Teacher).order_by(Teacher.name))]


@router.put("/director/rates/{teacher_id}")
def set_rate(teacher_id: str, body: RateBody, user: User = Director, db: Session = DB) -> dict:
    get(db, Teacher, teacher_id)
    item = db.get(Rate, teacher_id) or Rate(teacher_id=teacher_id)
    item.individual, item.group = body.individual, body.group
    db.add(item)
    return {}


@router.get("/office/pay/{month}")
def pay_month(month: str, user: User = Office, db: Session = DB) -> dict:
    return pay.month_view(db, month)


@router.post("/office/pay/{month}/close")
def close_month(month: str, user: User = Office, db: Session = DB) -> dict:
    invoicing.lock(db)
    pay.close(db, month, user.name)
    return {}


@router.get("/office/pay/{month}/export.csv")
def export_month(month: str, user: User = Office, db: Session = DB) -> Response:
    return Response(pay.export(db, month), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="mzdy-{month}.csv"'})


@router.get("/office/months")
def closed_months(user: User = Office, db: Session = DB) -> list:
    return [m.month for m in db.scalars(select(MonthClose).order_by(MonthClose.month.desc()))]


# --- invoices and payments ------------------------------------------------------------------

class Issue(BaseModel):
    family_ids: list[str] | None = None


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class Assign(BaseModel):
    invoice_number: str = Field(max_length=20)


class Note(BaseModel):
    note: str = Field(min_length=1, max_length=300)


@router.get("/office/terms")
def terms(user: User = Office, db: Session = DB) -> list:
    return [{"id": t.id, "label": invoicing.term_label(t), "start": t.start_date.isoformat()}
            for t in db.scalars(select(Term).order_by(Term.start_date))]


@router.get("/office/invoicing/{term_id}")
def preview(term_id: str, user: User = Office, db: Session = DB) -> dict:
    term = get(db, Term, term_id)
    drafts = invoicing.preview(db, term, clock.today())
    return {"term": invoicing.term_label(term), "start": term.start_date.isoformat(), "invoices": drafts,
            "total": sum(x["total"] for x in drafts)}


@router.post("/office/invoicing/{term_id}")
def issue(term_id: str, body: Issue, user: User = Office, db: Session = DB) -> dict:
    made = invoicing.issue(db, get(db, Term, term_id), body.family_ids)
    return {"issued": len(made), "numbers": [x.number for x in made]}


@router.get("/office/invoices")
def invoices(family_id: str | None = None, status: str | None = None, user: User = Office,
             db: Session = DB) -> list:
    query = select(Invoice).order_by(Invoice.year.desc(), Invoice.seq.desc())
    if family_id:
        query = query.where(Invoice.family_id == family_id)
    if status:
        query = query.where(Invoice.status == status)
    return [invoice_view(db, x) for x in db.scalars(query)]


@router.get("/office/invoices/{invoice_id}")
def invoice(invoice_id: str, user: User = Office, db: Session = DB) -> dict:
    return invoice_view(db, get(db, Invoice, invoice_id), lines=True)


@router.post("/office/invoices/{invoice_id}/cancel")
def cancel_invoice(invoice_id: str, body: Reason, user: User = Office, db: Session = DB) -> dict:
    invoicing.cancel(db, invoice_id, body.reason)
    return {}


@router.post("/office/bank-statement")
def bank_statement(file: UploadFile = File(), user: User = Office, db: Session = DB) -> dict:
    content = file.file.read(MAX_FILE + 1)
    if len(content) > MAX_FILE:
        raise AppError("file_too_big", 413)
    return payments.import_statement(db, content)


@router.get("/office/payments")
def payment_list(status: str = "unmatched", user: User = Office, db: Session = DB) -> list:
    numbers = {x.id: x.number for x in db.scalars(select(Invoice))}
    return [{"id": p.id, "source": p.source, "date": p.date.isoformat(), "amount": float(p.amount),
             "currency": p.currency, "variable_symbol": p.variable_symbol, "account_name": p.account_name,
             "message": p.message, "status": p.status, "reason": p.reason, "note": p.note,
             "invoice": numbers.get(p.invoice_id)}
            for p in db.scalars(select(Payment).where(Payment.status == status)
                                .order_by(Payment.date.desc(), Payment.imported_at.desc()).limit(500))]


@router.post("/office/payments/{payment_id}/assign")
def assign(payment_id: str, body: Assign, user: User = Office, db: Session = DB) -> dict:
    payments.assign(db, payment_id, body.invoice_number)
    return {}


@router.post("/office/payments/{payment_id}/dismiss")
def dismiss(payment_id: str, body: Note, user: User = Office, db: Session = DB) -> dict:
    payment = get(db, Payment, payment_id)
    if payment.status != "unmatched":
        raise AppError("payment_not_open")
    payment.status, payment.note = "dismissed", body.note
    return {}


@router.post("/office/payments/{payment_id}/reopen")
def reopen(payment_id: str, user: User = Office, db: Session = DB) -> dict:
    payments.reopen(db, payment_id)
    return {}


@router.get("/office/unpaid")
def unpaid(user: User = Office, db: Session = DB) -> dict:
    """All invoices waiting for money; `overdue` marks the 30-days list."""
    rows = [invoice_view(db, x) for x in db.scalars(
        select(Invoice).where(Invoice.status == "issued").order_by(Invoice.due_on))]
    return {"invoices": rows, "owed": sum(r["remaining"] for r in rows),
            "overdue_owed": sum(r["remaining"] for r in rows if r["overdue"])}


@router.get("/office/refunds")
def refunds(user: User = Office, db: Session = DB) -> list:
    """Money back that is owed and waits for the family's next invoice."""
    families = {f.id: f for f in db.scalars(select(Family))}
    return [{"family_id": family_id, "family": families[family_id].name,
             "left": families[family_id].left_on is not None, "lesson_id": x["lesson_id"],
             "child_id": x["child_id"], "amount": -x["amount"], **x["details"]}
            for family_id, rows in invoicing.refunds_owed(db, clock.today()).items() if family_id in families
            for x in rows]


@router.post("/office/refunds/{lesson_id}/{child_id}/paid")
def refund_paid(lesson_id: str, child_id: str, user: User = Office, db: Session = DB) -> dict:
    invoicing.lock(db)
    for family_id, rows in invoicing.refunds_owed(db, clock.today()).items():
        for x in rows:
            if x["lesson_id"] == lesson_id and x["child_id"] == child_id:
                db.add(RefundPaid(lesson_id=lesson_id, child_id=child_id, family_id=family_id,
                                  amount=-x["amount"], paid_on=clock.today()))
                return {}
    raise not_found("refund")


# --- the summer course ----------------------------------------------------------------------

class SummerPrice(BaseModel):
    price: int = Field(ge=1, le=1_000_000)


class SummerChoice(BaseModel):
    child_id: str


def summer_view(db: Session, c: SummerCourse) -> dict:
    return {"id": c.id, "first_day": c.start_date.isoformat(), "last_day": c.end_date.isoformat(),
            "start": c.start_time, "end": c.end_time, "room": c.room, "building": c.building, "price": c.price,
            "booked": summer.booked(db, c.id), "places": summer.PLACES, "minimum": summer.MINIMUM,
            "decided_on": (c.start_date - timedelta(days=summer.DECIDE_DAYS)).isoformat(),
            "confirmed": c.confirmed_on is not None, "cancelled": c.cancelled_on is not None,
            "cancel_reason": c.cancel_reason}


def booking_view(b: SummerBooking) -> dict:
    return {"id": b.id, "family_id": b.family_id, "child_id": b.child_id, "child": b.child_name,
            "amount": b.amount, "status": b.status, "paid_on": b.paid_on and b.paid_on.isoformat(),
            "refunded_on": b.refunded_on and b.refunded_on.isoformat()}


@router.get("/office/summer-courses")
def summer_courses(user: User = Office, db: Session = DB) -> list:
    families = {f.id: f for f in db.scalars(select(Family))}
    result = []
    for c in db.scalars(select(SummerCourse).order_by(SummerCourse.start_date.desc())):
        rows = db.scalars(select(SummerBooking).where(
            SummerBooking.course_id == c.id, SummerBooking.paid_on.is_not(None))
            .order_by(SummerBooking.child_name))
        result.append(summer_view(db, c) | {"bookings": [
            booking_view(b) | {"parent": families[b.family_id].name if b.family_id in families else "",
                               "email": families[b.family_id].email if b.family_id in families else ""}
            for b in rows]})
    return result


@router.put("/director/summer-courses/{course_id}/price")
def set_summer_price(course_id: str, body: SummerPrice, user: User = Director, db: Session = DB) -> dict:
    """A place already booked keeps what was paid."""
    get(db, SummerCourse, course_id).price = body.price
    return {}


@router.post("/office/summer-courses/{course_id}/cancel")
def cancel_summer_course(course_id: str, user: User = Office, db: Session = DB) -> dict:
    """For a wrong date or another reason of the school's: the same as the automatic cancel."""
    invoicing.lock(db)
    course = get(db, SummerCourse, course_id)
    if course.cancelled_on:
        raise AppError("summer_course_closed")
    if clock.today() >= course.start_date:
        raise AppError("in_the_past")
    summer.cancel(db, course, "school")
    db.commit()
    summer.send_refunds(db)
    return {}


@router.get("/family/summer-courses")
def my_summer_courses(user: User = Parent, db: Session = DB) -> dict:
    today = clock.today()
    children = db.scalars(select(Child).where(Child.family_id == user.family_id).order_by(Child.name)).all()
    result = []
    for c in db.scalars(select(SummerCourse).where(SummerCourse.end_date >= today)
                        .order_by(SummerCourse.start_date)):
        mine = db.scalars(select(SummerBooking).where(
            SummerBooking.course_id == c.id, SummerBooking.family_id == user.family_id)).all()
        paid = [b for b in mine if b.paid_on]
        # A cancelled or unpriced course concerns only those who paid for it.
        if not paid and (c.price is None or c.cancelled_on):
            continue
        has_place = {b.child_id for b in mine if b.status == "booked"}
        view = summer_view(db, c)
        view.pop("booked")
        result.append(view | {
            "open": summer.is_open(c, today), "free": max(0, summer.PLACES - summer.taken(db, c.id)),
            "bookings": [booking_view(b) for b in paid],
            "children": [{"id": x.id, "name": x.name} for x in children
                         if x.id not in has_place and x.birth_date
                         and summer.AGE_MIN <= summer.age_on(x.birth_date, c.start_date) <= summer.AGE_MAX]})
    return {"courses": result, "age_min": summer.AGE_MIN, "age_max": summer.AGE_MAX,
            "card_test_mode": cards.provider().name == "test"}


@router.post("/family/summer-courses/{course_id}/book")
def book_summer_course(course_id: str, body: SummerChoice, user: User = Parent, db: Session = DB) -> dict:
    summer.daily(db, clock.today())  # a course due to be cancelled takes no more money
    db.commit()
    booking = summer.start_booking(db, user.family_id, course_id, body.child_id)
    return {"url": cards.provider().start(booking.id, booking.amount, "Songthrush: summer course")}


# --- instruments ----------------------------------------------------------------------------

class InstrumentBody(BaseModel):
    number: str = Field(min_length=1, max_length=20)
    kind: str = Field(pattern="^(violin|cello|flute|guitar)$")
    size: str = Field("", max_length=10)
    status: str = Field("available", pattern="^(available|repair|retired)$")
    condition: str = Field("", max_length=300)


class NewRental(BaseModel):
    instrument_id: str
    child_id: str
    term_id: str


class Return(BaseModel):
    condition: str = Field(pattern="^(good|damaged)$")
    note: str = Field("", max_length=300)
    needs_repair: bool = False


@router.get("/office/instruments")
def instruments(user: User = Office, db: Session = DB) -> dict:
    return {
        "instruments": [{k: getattr(i, k) for k in ("id", "number", "kind", "size", "status", "condition")}
                        for i in db.scalars(select(Instrument).order_by(Instrument.number))],
        "rentals": [rental_view(db, r)
                    for r in db.scalars(select(Rental).order_by(Rental.rented_on.desc()))],
        "children": [{"id": c.id, "name": c.name}
                     for c in db.scalars(select(Child).order_by(Child.name))],
    }


@router.post("/office/instruments")
def add_instrument(body: InstrumentBody, user: User = Office, db: Session = DB) -> dict:
    if db.scalar(select(Instrument.id).where(Instrument.number == body.number)):
        raise AppError("number_taken")
    item = Instrument(**body.model_dump())
    db.add(item)
    db.flush()
    return {"id": item.id}


@router.patch("/office/instruments/{instrument_id}")
def change_instrument(instrument_id: str, body: InstrumentBody, user: User = Office, db: Session = DB) -> dict:
    item = get(db, Instrument, instrument_id)
    if db.scalar(select(Instrument.id).where(Instrument.number == body.number, Instrument.id != item.id)):
        raise AppError("number_taken")
    status = item.status
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    if status == "rented":
        item.status = status  # only a recorded return ends a rental
    return {}


@router.post("/office/rentals")
def rent(body: NewRental, user: User = Office, db: Session = DB) -> dict:
    invoicing.lock(db)
    item = get(db, Instrument, body.instrument_id)
    child = get(db, Child, body.child_id)
    get(db, Term, body.term_id)
    if item.status != "available":
        raise AppError("instrument_not_available", state=item.status)
    rental = Rental(instrument_id=item.id, instrument=item, family_id=child.family_id, child_id=child.id,
                    child_name=child.name, term_id=body.term_id, rented_on=clock.today())
    item.status = "rented"
    db.add(rental)
    db.flush()
    return {"id": rental.id}


@router.post("/office/rentals/{rental_id}/return")
def give_back(rental_id: str, body: Return, user: User = Office, db: Session = DB) -> dict:
    invoicing.lock(db)
    rental = get(db, Rental, rental_id)
    if rental.returned_on:
        raise AppError("already_returned")
    rental.returned_on, rental.return_condition, rental.return_note = clock.today(), body.condition, body.note
    rental.instrument.status = "repair" if body.needs_repair else "available"
    rental.instrument.condition = body.note or rental.instrument.condition
    return {}


@router.post("/office/rentals/{rental_id}/deposit-returned")
def deposit_returned(rental_id: str, user: User = Office, db: Session = DB) -> dict:
    invoicing.lock(db)
    rental = get(db, Rental, rental_id)
    if not rental.returned_on or rental.return_condition != "good":
        raise AppError("deposit_needs_good_return")
    if not deposit_paid(db, rental):
        raise AppError("deposit_not_paid")
    rental.deposit_returned_on = rental.deposit_returned_on or clock.today()
    return {}


# --- parents --------------------------------------------------------------------------------

class CardResult(BaseModel):
    outcome: str = Field(pattern="^(pay|decline)$")


def my_invoice(db: Session, user: User, invoice_id: str) -> Invoice:
    item = db.get(Invoice, invoice_id)
    if not item or item.family_id != user.family_id:
        raise not_found("invoice")
    return item


@router.get("/family/invoices")
def my_invoices(user: User = Parent, db: Session = DB) -> dict:
    return {
        "invoices": [invoice_view(db, x, lines=True) for x in db.scalars(
            select(Invoice).where(Invoice.family_id == user.family_id)
            .order_by(Invoice.year.desc(), Invoice.seq.desc()))],
        "rentals": [rental_view(db, r) for r in db.scalars(
            select(Rental).where(Rental.family_id == user.family_id).order_by(Rental.rented_on.desc()))],
        "card_test_mode": cards.provider().name == "test",
    }


@router.post("/family/invoices/{invoice_id}/pay-card")
def pay_by_card(invoice_id: str, user: User = Parent, db: Session = DB) -> dict:
    item = my_invoice(db, user, invoice_id)
    if item.status != "issued":
        raise AppError("invoice_not_open")
    amount = payments.unpaid_remainder(db, item)
    session = CardSession(invoice_id=item.id, family_id=user.family_id, amount=amount)
    db.add(session)
    db.flush()
    return {"url": cards.provider().start(session.id, amount, f"Songthrush {item.number}")}


def my_session(db: Session, user: User, session_id: str) -> CardSession:
    item = db.scalar(select(CardSession).where(CardSession.id == session_id).with_for_update())
    if not item or item.family_id != user.family_id:
        raise not_found("payment")
    return item


def my_booking(db: Session, user: User, session_id: str) -> SummerBooking | None:
    item = db.scalar(select(SummerBooking).where(SummerBooking.id == session_id).with_for_update())
    return item if item and item.family_id == user.family_id else None


@router.get("/family/card/{session_id}")
def card_session(session_id: str, user: User = Parent, db: Session = DB) -> dict:
    booking = my_booking(db, user, session_id)
    if booking:
        status = {"paying": "open", "booked": "paid", "declined": "declined"}.get(booking.status, "refunded")
        return {"amount": booking.amount, "number": None, "child": booking.child_name, "status": status,
                "test": cards.provider().name == "test"}
    item = my_session(db, user, session_id)
    invoice = db.get(Invoice, item.invoice_id)
    return {"amount": item.amount, "number": invoice.number, "status": item.status,
            "test": cards.provider().name == "test"}


@router.post("/family/card/{session_id}/test-result")
def card_test_result(session_id: str, body: CardResult, user: User = Parent, db: Session = DB) -> dict:
    """The test provider's page reports here. It does not exist with any other provider."""
    provider = cards.provider()
    if provider.name != "test":
        raise not_found("payment")
    summer.daily(db, clock.today())
    db.commit()
    invoicing.lock(db)
    booking = my_booking(db, user, session_id)
    if booking:
        if booking.status != "paying":
            raise AppError("payment_not_open")
        if not provider.paid(booking.id, body.model_dump()):
            booking.status = "declined"
            return {"status": "declined"}
        summer.paid(db, booking)
        db.commit()
        summer.send_refunds(db)
        return {"status": "paid" if booking.status == "booked" else "refunded"}
    item = my_session(db, user, session_id)
    if item.status != "open":
        raise AppError("payment_not_open")
    invoice = db.get(Invoice, item.invoice_id)
    if not provider.paid(item.id, body.model_dump()):
        item.status = "declined"
        return {"status": "declined"}
    item.status = "paid"
    payment = Payment(
        source="card", date=clock.today(), amount=item.amount, currency="CZK",
        variable_symbol=money.variable_symbol(invoice.number), account_name=user.name,
        message="test card", key=f"card:{item.id}")
    if invoice.status == "issued" and item.amount == payments.unpaid_remainder(db, invoice):
        payment.status, payment.invoice_id = "matched", invoice.id
        db.add(payment)
        invoicing.settle(db, invoice)
    else:  # paid meanwhile by bank, or the invoice changed: the office sorts it out
        payments.match(db, payment)
    return {"status": "paid"}


@router.get("/export/me")
def export_me(user: User = Parent, db: Session = DB) -> dict:
    found = db.scalars(select(Invoice).where(Invoice.family_id == user.family_id)).all()
    paid = db.scalars(select(Payment).where(Payment.invoice_id.in_([x.id for x in found])))
    family = db.get(Family, user.family_id)
    return {
        "billing_contact": family and {"name": family.name, "email": family.email, "address": family.address},
        "invoices": [invoice_view(db, x, lines=True) for x in found],
        "payments": [{"source": p.source, "date": p.date.isoformat(), "amount": float(p.amount),
                      "account_name": p.account_name, "message": p.message} for p in paid],
        "rentals": [rental_view(db, r) for r in db.scalars(
            select(Rental).where(Rental.family_id == user.family_id))],
        "courses_for_billing": [
            {"child": e.child_name, "course": e.course, "from": e.start_date.isoformat()}
            for e in db.scalars(select(Enrolment).where(Enrolment.family_id == user.family_id))],
        "summer_course_bookings": [
            booking_view(b) for b in db.scalars(
                select(SummerBooking).where(SummerBooking.family_id == user.family_id))],
        "money_back_paid_by_hand": [
            {"amount": r.amount, "date": r.paid_on.isoformat()}
            for r in db.scalars(select(RefundPaid).where(RefundPaid.family_id == user.family_id))],
    }
