from datetime import date
from typing import Any

from sqlalchemy import JSON, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from songthrush.common.db import Base


class Price(Base):
    """The price of one term, in whole CZK."""

    __tablename__ = "prices"

    # The school year by the calendar year in which it starts: 2026 is 2026/27.
    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    item: Mapped[str] = mapped_column(String(40), primary_key=True)
    czk: Mapped[int] = mapped_column(Integer)


class Payer(Base):
    """A family, as school last told it."""

    __tablename__ = "payers"

    family_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    account_id: Mapped[str] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    # {"courses": [...], "money_back": [...]}; see school/billing_feed.py
    facts: Mapped[dict[str, Any]] = mapped_column(JSON)


class Invoice(Base):
    """A sent invoice. Only its state ever changes."""

    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)  # 2026-0001
    family_id: Mapped[int] = mapped_column(Integer)
    account_id: Mapped[str] = mapped_column(String(36))
    family: Mapped[str] = mapped_column(String(200))  # the name on the invoice
    year: Mapped[int] = mapped_column(Integer)  # the school year
    term: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))  # term, further
    state: Mapped[str] = mapped_column(String(10))  # sent, cancelled
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    total: Mapped[int] = mapped_column(Integer)  # whole CZK
    school: Mapped[dict[str, str]] = mapped_column(JSON)  # the school's details then


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    kind: Mapped[str] = mapped_column(String(12))  # course, discount, rent, deposit, money_back
    amount: Mapped[int] = mapped_column(Integer)  # whole CZK; negative takes off
    # student_id, student, course and what the amount came from
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class SchoolDetails(Base):
    __tablename__ = "school_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(200))
    company_number: Mapped[str] = mapped_column(String(200))
    bank_account: Mapped[str] = mapped_column(String(200))
