from datetime import date
from datetime import date as Day
from typing import Any

from sqlalchemy import JSON, BigInteger, Date, Float, ForeignKey, Integer, String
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
    # {"courses", "money_back", "rentals", "returns", "sent", "gone"}; see school/billing_feed.py
    facts: Mapped[dict[str, Any]] = mapped_column(JSON)
    # The oldest due date of an unpaid invoice, as school was last told.
    debt_told: Mapped[date | None] = mapped_column(Date)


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
    state: Mapped[str] = mapped_column(String(10))  # sent, paid, cancelled
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    total: Mapped[int] = mapped_column(Integer)  # whole CZK
    school: Mapped[dict[str, str]] = mapped_column(JSON)  # the school's details then
    paid_on: Mapped[date | None] = mapped_column(Date)
    reminded_on: Mapped[date | None] = mapped_column(Date)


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


class Payment(Base):
    """A row of a bank file, or a successful card payment."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(8))  # bank, card
    fingerprint: Mapped[str] = mapped_column(String(80), unique=True)
    date: Mapped[Day] = mapped_column(Date)
    hellers: Mapped[int] = mapped_column(BigInteger)  # negative: money that went out
    currency: Mapped[str] = mapped_column(String(3))
    variable_symbol: Mapped[str] = mapped_column(String(20))
    account_name: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(10))  # open, matched, assigned, set_aside


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"))
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    hellers: Mapped[int] = mapped_column(BigInteger)


class CardCheckout(Base):
    __tablename__ = "card_checkouts"

    reference: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    account_id: Mapped[str] = mapped_column(String(36))
    hellers: Mapped[int] = mapped_column(BigInteger)
    result: Mapped[str | None] = mapped_column(String(8))  # paid, failed


class MoneyBackPaid(Base):
    """Money back for one lesson that the office paid by bank."""

    __tablename__ = "money_back_paid"

    family_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    lesson_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    student_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    amount: Mapped[int] = mapped_column(Integer)  # whole CZK
    paid_on: Mapped[Day] = mapped_column(Date)


class DepositPaidBack(Base):
    """The deposit of a returned instrument that the office paid back by bank."""

    __tablename__ = "deposits_paid_back"

    rental_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    amount: Mapped[int] = mapped_column(Integer)  # whole CZK
    paid_on: Mapped[Day] = mapped_column(Date)


class TeacherRate(Base):
    """A teacher's rates for one hour, as set at a time. The latest are in force."""

    __tablename__ = "teacher_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[str] = mapped_column(String(36))  # the account id
    individual: Mapped[int] = mapped_column(Integer)  # whole CZK
    group: Mapped[int] = mapped_column("group_rate", Integer)
    set_at: Mapped[float] = mapped_column(Float(precision=53))


class PayMonth(Base):
    """A month that school closed."""

    __tablename__ = "pay_months"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    month: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)


class PayRow(Base):
    """A teacher's hours and rates in a closed month. They never change once both are set."""

    __tablename__ = "pay_rows"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    month: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    teacher_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    teacher: Mapped[str] = mapped_column(String(200))  # the name then
    individual_minutes: Mapped[int] = mapped_column(Integer)
    group_minutes: Mapped[int] = mapped_column(Integer)
    individual_rate: Mapped[int | None] = mapped_column(Integer)
    group_rate: Mapped[int | None] = mapped_column(Integer)
