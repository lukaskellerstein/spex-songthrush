"""Invoices: the office sees, cancels and sets them up; a parent sees their own."""

from collections import Counter
from datetime import date
from datetime import date as Day
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.billing import invoicing, numbering, pdf
from songthrush.billing.models import Invoice, InvoiceLine, Payer, SchoolDetails
from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.common.fields import Name

router = APIRouter(prefix="/api/billing")
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my/invoices")

Language = Literal["cs", "en"]


class LineView(BaseModel):
    kind: str  # course, discount, rent, deposit, money_back
    amount: int
    student_id: int
    student: str
    course: str
    date: Day | None = None  # money back: the lesson
    lessons_charged: int | None = None
    lessons_total: int | None = None


class InvoiceView(BaseModel):
    id: int
    number: str
    variable_symbol: str
    family: str
    year: int
    term: int
    kind: str  # term, further
    state: str  # sent, paid, cancelled
    issued_on: date
    due_on: date
    total: int
    paid_on: date | None
    owed: float  # what is still to pay, in CZK
    lines: list[LineView]


class Numbering(BaseModel):
    year: int = Field(ge=2000, le=2100)
    first: int = Field(ge=1, le=999_999)


class Details(BaseModel):
    name: Name
    address: Name
    company_number: Name
    bank_account: Name


class Waiting(BaseModel):
    year: int
    item: str
    families: int


def _lines(db: Session, invoice: Invoice) -> list[LineView]:
    query = select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id)
    return [
        LineView(
            kind=line.kind,
            amount=line.amount,
            student_id=line.data["student_id"],
            student=line.data["student"],
            course=line.data["course"],
            date=line.data.get("date"),
            lessons_charged=line.data.get("left"),
            lessons_total=line.data.get("lessons"),
        )
        for line in db.scalars(query.order_by(InvoiceLine.id))
    ]


def view(db: Session, invoice: Invoice) -> InvoiceView:
    keys = ("id", "number", "family", "year", "term", "kind", "state", "issued_on", "due_on")
    return InvoiceView(
        **{key: getattr(invoice, key) for key in keys},
        total=invoice.total,
        paid_on=invoice.paid_on,
        owed=invoicing.owed(db, invoice) / 100,
        variable_symbol=invoice.number.replace("-", ""),
        lines=_lines(db, invoice),
    )


TEXTS = {
    "cs": {
        "title": "Faktura",
        "cancelled": "STORNOVÁNO – tuto fakturu neplaťte",
        "supplier": "Dodavatel",
        "company_number": "IČO",
        "customer": "Odběratel",
        "issued": "Datum vystavení",
        "due": "Datum splatnosti",
        "bank": "Číslo účtu",
        "symbol": "Variabilní symbol",
        "total": "Celkem k úhradě",
        "course": "Kurzovné",
        "discount": "Sourozenecká sleva 10 %",
        "rent": "Nájem nástroje",
        "deposit": "Kauce za nástroj",
        "money_back": "Vrácení za neuskutečněnou hodinu",
        "lessons": "lekcí",
    },
    "en": {
        "title": "Invoice",
        "cancelled": "CANCELLED – do not pay this invoice",
        "supplier": "Supplier",
        "company_number": "Company number",
        "customer": "Customer",
        "issued": "Issued on",
        "due": "Due on",
        "bank": "Bank account",
        "symbol": "Variable symbol",
        "total": "Total to pay",
        "course": "Course fee",
        "discount": "Sibling discount 10 %",
        "rent": "Instrument rent",
        "deposit": "Instrument deposit",
        "money_back": "Money back for a lesson not given",
        "lessons": "lessons",
    },
}


def _day(day: date, language: str) -> str:
    if language == "cs":
        return f"{day.day}. {day.month}. {day.year}"
    return day.strftime("%d/%m/%Y")


def _pdf(db: Session, invoice: Invoice, language: str) -> Response:
    t = TEXTS[language]
    shown = view(db, invoice)
    school = invoice.school
    rows = [(t["cancelled"], "")] if invoice.state == "cancelled" else []
    rows += [
        (f"{t['supplier']}: {school['name']}", ""),
        (school["address"], ""),
        (f"{t['company_number']}: {school['company_number']}", ""),
        ("", ""),
        (f"{t['customer']}: {invoice.family}", ""),
        ("", ""),
        (f"{t['issued']}: {_day(invoice.issued_on, language)}", ""),
        (f"{t['due']}: {_day(invoice.due_on, language)}", ""),
        (f"{t['bank']}: {school['bank_account']}", ""),
        (f"{t['symbol']}: {shown.variable_symbol}", ""),
        ("", ""),
    ]
    for line in shown.lines:
        text = f"{t[line.kind]}: {line.student}, {line.course}"
        if line.date:
            text += f", {_day(line.date, language)}"
        elif line.kind == "course" and line.lessons_charged != line.lessons_total:
            text += f" ({line.lessons_charged}/{line.lessons_total} {t['lessons']})"
        rows.append((text, f"{line.amount} Kč"))
    rows += [("", ""), (t["total"], f"{invoice.total} Kč")]
    return Response(
        pdf.document(f"{t['title']} {invoice.number}", rows),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice.number}.pdf"'},
    )


def _all(db: Session, *conditions) -> list[InvoiceView]:
    query = select(Invoice).where(*conditions).order_by(Invoice.id.desc())
    return [view(db, invoice) for invoice in db.scalars(query)]


@office.get("/invoices")
def list_invoices(db: Session = Depends(get_db)) -> list[InvoiceView]:
    return _all(db)


@office.get("/invoices/{invoice_id}/pdf")
def any_pdf(invoice_id: int, lang: Language = "cs", db: Session = Depends(get_db)) -> Response:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "not_found")
    return _pdf(db, invoice, lang)


@office.post("/invoices/{invoice_id}/cancel")
def cancel(invoice_id: int, db: Session = Depends(get_db)) -> InvoiceView:
    """The wrong invoice keeps its number and lines. A new one is made at once from what
    school says now."""
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "not_found")
    db.scalar(select(Payer).where(Payer.family_id == invoice.family_id).with_for_update())
    db.refresh(invoice)
    if invoice.state == "cancelled":
        raise HTTPException(409, "already_cancelled")
    if invoice.state == "paid" or invoicing.allocated(db, invoice):
        raise HTTPException(409, "already_paid")
    invoice.state = "cancelled"
    db.flush()
    invoicing.reconcile(db, invoice.family_id)
    db.commit()
    return view(db, invoice)


@office.get("/numbering/{year}")
def next_number(year: int, db: Session = Depends(get_db)) -> Numbering:
    return Numbering(year=year, first=numbering.peek(db, year))


@office.put("/numbering")
def set_numbering(body: Numbering, db: Session = Depends(get_db)) -> Numbering:
    """The first number of a year, while it has no invoice."""
    numbering.set_first(db, body.year, body.first)
    used = select(Invoice.id).where(Invoice.number.startswith(f"{body.year}-")).limit(1)
    if db.scalar(used) is not None:
        raise HTTPException(409, "numbering_started")
    db.commit()
    return body


@office.get("/details")
def read_details(db: Session = Depends(get_db)) -> Details:
    return Details(**invoicing.school_details(db))


@office.put("/details")
def set_details(body: Details, db: Session = Depends(get_db)) -> Details:
    """Invoices made from now on carry these; the older ones stay as they are."""
    db.merge(SchoolDetails(id=1, **body.model_dump()))
    db.commit()
    return body


@office.get("/waiting-for-price")
def waiting_for_price(db: Session = Depends(get_db)) -> list[Waiting]:
    counts: Counter[tuple[int, str]] = Counter()
    for payer in db.scalars(select(Payer)):
        counts.update(invoicing.missing_prices(db, payer))
    return [Waiting(year=y, item=i, families=n) for (y, i), n in sorted(counts.items())]


@mine.get("")
def my_invoices(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[InvoiceView]:
    return _all(db, Invoice.account_id == principal.id)


@mine.get("/{invoice_id}/pdf")
def my_pdf(
    invoice_id: int,
    lang: Language = "cs",
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Response:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or invoice.account_id != principal.id:
        raise HTTPException(404, "not_found")
    return _pdf(db, invoice, lang)


router.include_router(office)
router.include_router(mine)
