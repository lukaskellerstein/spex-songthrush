import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.db import new_metadata
from common.models import Shared, new_id


class Base(DeclarativeBase):
    metadata = new_metadata()


shared = Shared(Base)


# Copies of the school's data, kept from events. Never written by an endpoint.
class TeacherCopy(Base):
    __tablename__ = "teacher_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    active: Mapped[bool]


class CourseCopy(Base):
    __tablename__ = "course_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    instrument: Mapped[str | None] = mapped_column(String)
    minutes: Mapped[int]
    name_cs: Mapped[str] = mapped_column(String)
    name_en: Mapped[str] = mapped_column(String)


class TermCopy(Base):
    __tablename__ = "term_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    school_year_id: Mapped[uuid.UUID]
    year_label: Mapped[str] = mapped_column(String)
    number: Mapped[int]
    first_day: Mapped[date]
    last_day: Mapped[date]
    confirm_by: Mapped[date | None]


# Billing's own data.
class Price(Base):
    __tablename__ = "price"
    __table_args__ = (
        UniqueConstraint("school_year_id", "course_id"),
        CheckConstraint("amount >= 0", name="amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    school_year_id: Mapped[uuid.UUID]
    course_id: Mapped[uuid.UUID]
    amount: Mapped[int]  # whole CZK for one term


class PayRate(Base):
    __tablename__ = "pay_rate"
    __table_args__ = (
        UniqueConstraint("teacher_id", "kind", "valid_from"),
        CheckConstraint("kind IN ('individual', 'group')", name="kind"),
        CheckConstraint("per_hour >= 0", name="per_hour"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    teacher_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String)
    per_hour: Mapped[int]  # whole CZK
    valid_from: Mapped[date]


class SchoolDetails(Base):
    __tablename__ = "school_details"
    __table_args__ = (CheckConstraint("id = 1", name="single"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String)
    address: Mapped[str] = mapped_column(String)
    company_id: Mapped[str] = mapped_column(String)
    bank_account: Mapped[str] = mapped_column(String)


# More copies of the school's data.
class FamilyCopy(Base):
    __tablename__ = "family_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(String(2))
    contacts: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    left_on: Mapped[date | None]


class StudentCopy(Base):
    __tablename__ = "student_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String)
    birth_date: Mapped[date]


class FamilyDiscount(Base):
    """The family discount of one term: what share off, and whether instrument rent is covered.

    The director sets it until the term has an invoice; after that it never changes."""

    __tablename__ = "family_discount"
    __table_args__ = (
        UniqueConstraint("school_year_id", "term_number"),
        CheckConstraint("term_number IN (1, 2)", name="term_number"),
        CheckConstraint("percent >= 0 AND percent <= 100", name="percent"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    school_year_id: Mapped[uuid.UUID]
    term_number: Mapped[int]
    percent: Mapped[int]
    covers_rent: Mapped[bool] = mapped_column(default=False)


class EnrolmentCopy(Base):
    __tablename__ = "enrolment_copy"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    course_id: Mapped[uuid.UUID]
    term_id: Mapped[uuid.UUID] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(String)
    n: Mapped[int]
    k: Mapped[int]
    any_lesson_taken: Mapped[bool]
    # Set at the first charge and never changed after (R8).
    price: Mapped[int | None]
    charged_n: Mapped[int | None]
    charged_k: Mapped[int | None]
    discounted: Mapped[bool] = mapped_column(default=False)


# Invoices and money.
class NumberCounter(Base):
    __tablename__ = "number_counter"

    series: Mapped[str] = mapped_column(String, primary_key=True)  # invoice, credit_note
    year: Mapped[int] = mapped_column(primary_key=True)
    last: Mapped[int]


class Invoice(Base):
    __tablename__ = "invoice"
    __table_args__ = (
        CheckConstraint("state IN ('issued', 'paid')", name="state"),
        CheckConstraint("total >= 0", name="total"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    number: Mapped[str] = mapped_column(String, unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    term_id: Mapped[uuid.UUID]
    issued_on: Mapped[date]
    due_on: Mapped[date]
    total: Mapped[int]
    # Everything the document shows, as it was on the day.
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InvoiceLine(Base):
    __tablename__ = "invoice_line"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('course', 'adjustment', 'rent', 'rent_adjustment', 'deposit', 'credit_used')",
            name="kind",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    kind: Mapped[str] = mapped_column(String)
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    rental_id: Mapped[uuid.UUID | None]
    amount: Mapped[int]


class CreditNote(Base):
    __tablename__ = "credit_note"
    __table_args__ = (CheckConstraint("amount > 0", name="amount"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    number: Mapped[str] = mapped_column(String, unique=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    enrolment_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    amount: Mapped[int]
    # The part that lowers what the invoice asks; the rest became family credit.
    off_due: Mapped[int]
    reason: Mapped[str] = mapped_column(Text)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CreditEntry(Base):
    __tablename__ = "credit_entry"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    amount: Mapped[int]
    reason: Mapped[str] = mapped_column(String)  # money_back, adjustment, correction, used, repaid
    reference: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StatementImport(Base):
    __tablename__ = "statement_import"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    file_hash: Mapped[str] = mapped_column(String)
    loaded_by: Mapped[str] = mapped_column(String)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rows: Mapped[int]


class StatementRow(Base):
    __tablename__ = "statement_row"
    __table_args__ = (
        UniqueConstraint("row_hash", "occurrence"),
        CheckConstraint("state IN ('matched', 'to_sort', 'resolved')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("statement_import.id"))
    day: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String)
    symbol: Mapped[str] = mapped_column(String)
    account_name: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    row_hash: Mapped[str] = mapped_column(String)
    occurrence: Mapped[int]
    state: Mapped[str] = mapped_column(String, index=True)
    reason: Mapped[str | None] = mapped_column(String)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoice.id"))
    resolution: Mapped[str | None] = mapped_column(Text)


class CardPayment(Base):
    __tablename__ = "card_payment"
    __table_args__ = (
        CheckConstraint("state IN ('started', 'succeeded', 'failed', 'cancelled')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    provider_ref: Mapped[str] = mapped_column(String, unique=True)
    amount: Mapped[int]
    state: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FakeCard(Base):
    """What the pretend card provider remembers. A real provider keeps this itself."""

    __tablename__ = "fake_card"

    ref: Mapped[str] = mapped_column(String, primary_key=True)
    reference: Mapped[str] = mapped_column(String)
    amount: Mapped[int]
    language: Mapped[str] = mapped_column(String(2))
    return_url: Mapped[str] = mapped_column(String)
    state: Mapped[str] = mapped_column(String)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # For trying out a refund that does not go through: the next one fails once.
    refund_fails: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    refunded_key: Mapped[str | None] = mapped_column(String)


class SummerPayment(Base):
    """A card payment for a summer course place. No invoice stands behind it."""

    __tablename__ = "summer_payment"
    __table_args__ = (
        CheckConstraint("state IN ('started', 'succeeded', 'failed', 'cancelled')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    booking_id: Mapped[uuid.UUID] = mapped_column(index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    amount: Mapped[int]
    provider_ref: Mapped[str] = mapped_column(String, unique=True)
    state: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the school said the place is booked.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Who and what was paid for, as it was (research S8).
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)


class SummerRefund(Base):
    __tablename__ = "summer_refund"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('given_up', 'course_cancelled', 'no_place', 'office')", name="reason"
        ),
        CheckConstraint("state IN ('due', 'done', 'failed', 'by_hand')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    # One refund for one payment: money goes back once.
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("summer_payment.id"), unique=True)
    reason: Mapped[str] = mapped_column(String)
    requested_by: Mapped[str] = mapped_column(String)
    state: Mapped[str] = mapped_column(String, default="due")
    attempts: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(String, default="")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(Base):
    __tablename__ = "payment"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoice.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    source: Mapped[str] = mapped_column(String)  # bank, card, manual
    reference: Mapped[str] = mapped_column(String, unique=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FamilyBlockState(Base):
    """What the school was last told about a family."""

    __tablename__ = "family_block_state"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blocked: Mapped[bool]


class Instrument(Base):
    __tablename__ = "instrument"
    __table_args__ = (
        CheckConstraint("state IN ('available', 'rented', 'repair', 'retired')", name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    number: Mapped[str] = mapped_column(String, unique=True)
    type: Mapped[str] = mapped_column(String)
    size: Mapped[str] = mapped_column(String, default="")
    condition: Mapped[str] = mapped_column(String, default="")
    state: Mapped[str] = mapped_column(String, default="available")


class Rental(Base):
    __tablename__ = "rental"
    __table_args__ = (
        CheckConstraint("return_condition IN ('good', 'damaged')", name="return_condition"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    instrument_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instrument.id"), index=True)
    student_id: Mapped[uuid.UUID]
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    from_day: Mapped[date]
    returned_on: Mapped[date | None]
    return_condition: Mapped[str | None] = mapped_column(String)
    deposit_repaid_on: Mapped[date | None]


class MonthClose(Base):
    __tablename__ = "month_close"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # yyyy-mm
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[str] = mapped_column(String)


class PayLine(Base):
    __tablename__ = "pay_line"

    month: Mapped[str] = mapped_column(ForeignKey("month_close.month"), primary_key=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    teacher: Mapped[str] = mapped_column(String)
    individual_minutes: Mapped[int]
    individual_pay: Mapped[int]
    group_minutes: Mapped[int]
    group_pay: Mapped[int]
