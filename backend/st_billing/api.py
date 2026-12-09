import datetime as dt
import os

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from st_common import auth, clock
from st_common.app import Db
from st_common.errors import ApiError, not_found

from . import cards, instruments, invoicing, payments, payroll, summer
from .models import (Enrolment, Family, Instrument, Invoice, Line, Rate, Refund, Rental, SummerPayment, Term,
                     LessonFact)

family = APIRouter(prefix="/api/billing")
office = APIRouter(prefix="/api/billing", dependencies=[Depends(auth.staff)])
Parent = Depends(auth.parent)
Director = [Depends(auth.director)]


def row(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def account() -> str:
    return os.environ.get("BANK_ACCOUNT", "000000-0000000000/0000")


def invoice_view(s, i: Invoice) -> dict:
    lines = s.scalars(select(Line).where(Line.invoice_id == i.id))
    order = ["course", "discount", "rent", "deposit", "refund"]
    return {**row(i), "vs": invoicing.variable_symbol(i), "outstanding": invoicing.outstanding(s, i),
            "bank_account": account(), "overdue": bool(not i.paid_on and i.due < clock.today()),
            "lines": [row(x) for x in sorted(lines, key=lambda x: (order.index(x.kind), x.text_cs))]}


# ---------- parents ----------

@family.get("/me/invoices")
def mine(s: Db, who=Parent):
    rows = s.scalars(select(Invoice).where(Invoice.family_id == who.family_id).order_by(Invoice.number.desc()))
    return [invoice_view(s, i) for i in rows]


@family.post("/me/invoices/{invoice_id}/card")
def pay_by_card(invoice_id: str, s: Db, who=Parent):
    return {"url": cards.start(s, who.family_id, invoice_id)}


@family.get("/fake-card/{session_id}")
def fake_card(session_id: str, s: Db, who=Parent):
    session, invoice = cards.session_info(s, who.family_id, session_id)
    return {"amount": session.amount, "number": invoice.number, "status": session.status}


class Outcome(BaseModel):
    outcome: str


@family.post("/fake-card/{session_id}")
def fake_card_result(session_id: str, body: Outcome, s: Db, who=Parent):
    cards.complete(s, who.family_id, session_id, body.outcome)
    return {}


# Summer course: no sign-in. The booking id is random and only its parent has it.
@family.post("/public/summer/{booking_id}/card")
def pay_summer(booking_id: str, s: Db):
    return {"url": summer.start(s, booking_id)}


@family.get("/public/fake-card/{session_id}")
def summer_card(session_id: str, s: Db):
    return summer.info(s, session_id)


@family.post("/public/fake-card/{session_id}")
def summer_card_result(session_id: str, body: Outcome, s: Db):
    summer.complete(s, session_id, body.outcome)
    return {}


@family.get("/me/export")
def export(s: Db, who=Parent):
    invoices = s.scalars(select(Invoice).where(Invoice.family_id == who.family_id))
    return {"invoices": [invoice_view(s, i) for i in invoices],
            "rentals": [row(x) for x in s.scalars(select(Rental).where(Rental.family_id == who.family_id))],
            "money_back": [row(x) for x in s.scalars(select(Refund).where(Refund.family_id == who.family_id))],
            "card_payments": [row(x) for x in s.scalars(
                select(SummerPayment).where(SummerPayment.family_id == who.family_id))]}


# ---------- prices and pay rates (director) ----------

@office.get("/terms")
def terms(s: Db):
    return [{**row(t), "label": invoicing.term_label(t)} for t in s.scalars(select(Term).order_by(Term.starts))]


@office.get("/prices/{year_id}")
def get_prices(year_id: str, s: Db):
    return {"codes": invoicing.PRICE_CODES, "prices": invoicing.prices(s, year_id)}


@office.put("/prices/{year_id}", dependencies=Director)
def put_prices(year_id: str, body: dict[str, int], s: Db):
    invoicing.set_prices(s, year_id, body)
    return {}


@office.get("/rates")
def rates(s: Db):
    return [row(x) for x in s.scalars(select(Rate))]


class Rates(BaseModel):
    individual: int
    group: int


@office.put("/rates/{teacher_id}", dependencies=Director)
def put_rate(teacher_id: str, body: Rates, s: Db):
    payroll.set_rate(s, teacher_id, body.individual, body.group)
    return {}


# ---------- invoices and payments ----------

@office.get("/preview")
def preview(term_id: str, s: Db):
    return invoicing.preview(s, term_id)


class Send(BaseModel):
    term_id: str


@office.post("/send")
def send(body: Send, s: Db):
    return {"sent": invoicing.send(s, body.term_id)}


@office.get("/invoices")
def invoices(s: Db, q: str = ""):
    query = select(Invoice).order_by(Invoice.number.desc())
    if q:
        like = f"%{q.lower()}%"
        query = query.where(func.lower(Invoice.family_name).like(like) | Invoice.number.like(like))
    return [invoice_view(s, i) for i in s.scalars(query.limit(300))]


@office.get("/unpaid")
def unpaid(s: Db):
    return [invoice_view(s, i) for i in invoicing.long_unpaid(s)]


class BankFile(BaseModel):
    content: str = Field(max_length=2_000_000)


@office.post("/bank-import")
def bank_import(body: BankFile, s: Db):
    return payments.load(s, body.content)


@office.get("/payments/unmatched")
def unmatched(s: Db):
    return [row(p) for p in payments.unmatched(s)]


class Assign(BaseModel):
    number: str


@office.post("/payments/{payment_id}/assign")
def assign(payment_id: str, body: Assign, s: Db):
    payments.assign(s, payment_id, body.number)
    return {}


class Note(BaseModel):
    note: str = Field(max_length=500)


@office.post("/payments/{payment_id}/dismiss")
def dismiss(payment_id: str, body: Note, s: Db):
    payments.dismiss(s, payment_id, body.note)
    return {}


@office.get("/refunds")
def refunds(s: Db):
    current = set(s.scalars(select(Enrolment.family_id).join(Term, Term.id == Enrolment.term_id)
                            .where(Enrolment.status == "active", Term.ends >= clock.today())))
    out = []
    for r in invoicing.pending_refunds(s):
        f = s.get(Family, r.family_id)
        out.append({**row(r), "family_name": f.name if f else "", "amount": invoicing.refund_amount(s, r),
                    "continues": r.family_id in current})
    return out


@office.post("/refunds/{lesson_id}/{enrolment_id}/paid")
def refund_by_hand(lesson_id: str, enrolment_id: str, s: Db):
    invoicing.lock(s)
    r = s.get(Refund, (lesson_id, enrolment_id))
    if r is None:
        raise not_found()
    if r.invoice_id or r.paid_by_hand_on:
        raise ApiError("wrong_status")
    r.paid_by_hand_on = clock.today()
    return {}


# ---------- instruments ----------

@office.get("/instruments")
def all_instruments(s: Db):
    out = []
    for item in s.scalars(select(Instrument).order_by(Instrument.number)):
        rental = instruments.open_rental(s, item.id)
        status = "repair" if item.in_repair else "rented" if rental else "available"
        out.append({**row(item), "status": status, "rented_to": rental.student_name if rental else None})
    return out


class NewInstrument(BaseModel):
    number: str = Field(min_length=1, max_length=20)
    kind: str = Field(min_length=1, max_length=10)
    size: str = Field("", max_length=20)
    condition: str = Field("", max_length=300)


@office.post("/instruments")
def new_instrument(body: NewInstrument, s: Db):
    return row(instruments.add(s, **body.model_dump()))


class Repair(BaseModel):
    in_repair: bool


@office.post("/instruments/{instrument_id}/repair")
def repair(instrument_id: str, body: Repair, s: Db):
    instruments.set_repair(s, instrument_id, body.in_repair)
    return {}


@office.get("/students")
def students(s: Db):
    rows = s.execute(select(Enrolment.student_id, Enrolment.student_name, Family.name)
                     .join(Family, Family.id == Enrolment.family_id)
                     .where(Enrolment.status.in_(("active", "awaiting", "offered"))).distinct()
                     .order_by(Enrolment.student_name))
    return [{"id": i, "name": n, "family_name": f} for i, n, f in rows]


class NewRental(BaseModel):
    instrument_id: str
    student_id: str
    term_id: str


@office.post("/rentals")
def new_rental(body: NewRental, s: Db):
    return row(instruments.rent(s, **body.model_dump()))


@office.get("/rentals")
def rentals(s: Db):
    out = []
    for r in s.scalars(select(Rental).order_by(Rental.started.desc())):
        out.append({**row(r), "number": s.get(Instrument, r.instrument_id).number,
                    "deposit_due": instruments.deposit_due(s, r)})
    return out


class Return(BaseModel):
    condition: str = Field(max_length=300)
    good: bool
    repair: bool = False


@office.post("/rentals/{rental_id}/return")
def give_back(rental_id: str, body: Return, s: Db):
    instruments.give_back(s, rental_id, body.condition, body.good, body.repair)
    return {}


@office.post("/rentals/{rental_id}/deposit-returned")
def deposit_returned(rental_id: str, s: Db):
    instruments.pay_back_deposit(s, rental_id)
    return {}


# ---------- teachers' pay and numbers ----------

@office.get("/payroll")
def pay(year: int, month: int, s: Db):
    return payroll.month(s, year, month)


class Month(BaseModel):
    year: int
    month: int


@office.post("/payroll/close")
def close(body: Month, s: Db):
    payroll.close(s, body.year, body.month)
    return {}


@office.get("/payroll/file")
def pay_file(year: int, month: int, s: Db):
    content = "﻿" + payroll.file(s, year, month)
    return Response(content, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="odmeny-{year}-{month:02d}.csv"'})


@office.get("/overview")
def overview(s: Db):
    count, owed = invoicing.count_unpaid(s)
    return {"unpaid_count": count, "unpaid_total": owed, "hours": payroll.hours_by_month(s)}
