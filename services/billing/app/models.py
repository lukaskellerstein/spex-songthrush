"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from songthrush_common import clock
from songthrush_common.db import Base, UuidPk

_MONEY = Numeric(12, 2)


class Family(Base):
    """Projection of `school.family_changed`."""

    __tablename__ = "families"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    parent_name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str]
    language: Mapped[str]  # cs | en
    address: Mapped[str]
    status: Mapped[str]  # active | left
    version: Mapped[int]


class Enrolment(Base):
    """Projection of `school.enrolment_changed`. The names in both languages, the year
    and the term number are missing in events sent before billing needed them."""

    __tablename__ = "enrolments"

    enrolment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    student_id: Mapped[uuid.UUID]
    student_name: Mapped[str]
    term_id: Mapped[uuid.UUID] = mapped_column(index=True)
    term_name: Mapped[str]  # in the family's language
    term_start: Mapped[date]
    term_end: Mapped[date]
    year_name: Mapped[str | None]
    term_number: Mapped[int | None]
    course_id: Mapped[uuid.UUID]
    course_name: Mapped[str]  # in the family's language
    course_name_cs: Mapped[str | None]
    course_name_en: Mapped[str | None]
    kind: Mapped[str]
    term_price: Mapped[int | None]
    lessons_total: Mapped[int]
    lessons_billable: Mapped[int]
    status: Mapped[str]  # active | ended
    end_date: Mapped[date | None]  # the first day without lessons
    version: Mapped[int]


class Term(Base):
    """Projection of `school.term_changed`: also terms nobody is enrolled in."""

    __tablename__ = "terms"

    term_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    year_name: Mapped[str]
    number: Mapped[int]  # 1 | 2
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    version: Mapped[int]


class MoneyHold(Base):
    """A row: no reminder and no new block until the books are up to date (after a
    restore)."""

    __tablename__ = "money_hold"

    id: Mapped[int] = mapped_column(primary_key=True)  # 1
    since: Mapped[datetime]


class Invoice(Base):
    """Never updated and never deleted (a database trigger sees to it). Whether it is
    paid is derived from `payments`."""

    __tablename__ = "invoices"

    id: Mapped[UuidPk]
    year: Mapped[int]
    seq: Mapped[int]
    number: Mapped[str] = mapped_column(unique=True)  # YYYY-NNNN
    variable_symbol: Mapped[str] = mapped_column(unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    term_id: Mapped[uuid.UUID]
    issued_on: Mapped[date]
    due_on: Mapped[date]
    total: Mapped[int]
    # As they were on the day of issue.
    family_name: Mapped[str]
    parent_name: Mapped[str]
    address: Mapped[str]
    term_name_cs: Mapped[str]
    term_name_en: Mapped[str]
    account_name: Mapped[str]
    account_number: Mapped[str]
    school_address: Mapped[str] = mapped_column(default="")
    school_company_id: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[UuidPk]
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"))
    position: Mapped[int]
    kind: Mapped[str]  # course | discount | money_back | rent | deposit
    student_id: Mapped[uuid.UUID | None]
    student_name: Mapped[str]
    enrolment_id: Mapped[uuid.UUID | None]
    course_name_cs: Mapped[str]  # empty on a discount line; the instrument on rent and deposit
    course_name_en: Mapped[str]
    lesson_date: Mapped[date | None]  # money_back
    term_price: Mapped[int | None]  # course
    lessons_total: Mapped[int | None]
    lessons_billable: Mapped[int | None]
    rental_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rentals.id"))
    rent_term_id: Mapped[uuid.UUID | None]  # rent: the term it pays for
    amount: Mapped[int]  # signed


class CardPayment(Base):
    __tablename__ = "card_payments"

    id: Mapped[UuidPk]
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(_MONEY)
    status: Mapped[str] = mapped_column(default="pending")  # pending | declined | succeeded
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class BankRow(Base):
    __tablename__ = "bank_rows"

    id: Mapped[UuidPk]
    seq: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())  # load order
    identity: Mapped[str] = mapped_column(unique=True)
    date: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(_MONEY)  # negative: money going out
    currency: Mapped[str]
    variable_symbol: Mapped[str]
    account_name: Mapped[str]
    message: Mapped[str]
    state: Mapped[str]  # unmatched | matched | assigned | aside
    note: Mapped[str | None]
    uploaded_at: Mapped[datetime] = mapped_column(default=clock.now)


class Payment(Base):
    """Money received for an invoice. Undoing marks it, nothing is deleted."""

    __tablename__ = "payments"

    id: Mapped[UuidPk]
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), index=True)
    source: Mapped[str]  # card | bank
    bank_row_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bank_rows.id"))
    card_payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("card_payments.id"))
    amount: Mapped[Decimal] = mapped_column(_MONEY)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    undone_at: Mapped[datetime | None]


class Credit(Base):
    """Money back for a lesson, from `school.refund_due`; its id is the refund's."""

    __tablename__ = "credits"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    student_name: Mapped[str]
    course_name_cs: Mapped[str]
    course_name_en: Mapped[str]
    lesson_date: Mapped[date]
    amount: Mapped[int]
    term_id: Mapped[uuid.UUID]
    received_at: Mapped[datetime] = mapped_column(default=clock.now)


class CreditUse(Base):
    """Part of a credit taken off an invoice, or (no invoice) repaid by transfer."""

    __tablename__ = "credit_uses"

    id: Mapped[UuidPk]
    credit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("credits.id"), index=True)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id"))
    amount: Mapped[int]
    note: Mapped[str | None]
    used_on: Mapped[date]


class Reminder(Base):
    """One per invoice, ever."""

    __tablename__ = "reminders"

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), primary_key=True)
    sent_on: Mapped[date]


class FamilyBlock(Base):
    """What `billing.family_block_changed` last said. No row: never blocked."""

    __tablename__ = "family_blocks"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blocked: Mapped[bool]
    version: Mapped[int]


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[UuidPk]
    number: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]  # violin | cello | flute | guitar
    size: Mapped[str | None]  # violins only
    condition: Mapped[str]
    state: Mapped[str]  # available | rented | repair; changed with the rental


class Rental(Base):
    __tablename__ = "rentals"

    id: Mapped[UuidPk]
    instrument_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instruments.id"))
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    student_id: Mapped[uuid.UUID]
    student_name: Mapped[str]
    term_id: Mapped[uuid.UUID]  # the term it was rented for
    term_start: Mapped[date]
    term_name_cs: Mapped[str]
    term_name_en: Mapped[str]
    rented_on: Mapped[date]
    returned_on: Mapped[date | None]
    returned_good: Mapped[bool | None]
    return_note: Mapped[str | None]
    deposit_repaid_on: Mapped[date | None]
    deposit_repaid_note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class RentalPrices(Base):
    """One row, made by the migration."""

    __tablename__ = "rental_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    rent: Mapped[int]  # per term
    deposit: Mapped[int]  # once


class Teacher(Base):
    """Projection of `identity.account_changed` for role `teacher`."""

    __tablename__ = "teachers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    active: Mapped[bool]
    version: Mapped[int]


class TeacherRate(Base):
    """CZK per hour from a date on."""

    __tablename__ = "teacher_rates"

    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teachers.id"), primary_key=True)
    valid_from: Mapped[date] = mapped_column(primary_key=True)
    individual_rate: Mapped[int]
    group_rate: Mapped[int]


class ClosedMonth(Base):
    """Never updated and never deleted, nor are its rows (a database trigger)."""

    __tablename__ = "closed_months"

    month: Mapped[str] = mapped_column(primary_key=True)  # YYYY-MM
    closed_at: Mapped[datetime] = mapped_column(default=clock.now)


class PayRow(Base):
    """One teacher's month as it was on closing."""

    __tablename__ = "pay_rows"

    month: Mapped[str] = mapped_column(ForeignKey("closed_months.month"), primary_key=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    teacher_name: Mapped[str]
    individual_minutes: Mapped[int]
    group_minutes: Mapped[int]
    pay: Mapped[int]
