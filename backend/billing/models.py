from datetime import date, datetime

from sqlalchemy import JSON, DateTime, String, UniqueConstraint, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.web import new_id

Day = date  # for a column that is itself called date


class Base(DeclarativeBase):
    pass


def pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def key(**kw) -> Mapped[str]:
    return mapped_column(String(36), index=True, **kw)


# --- copies of what other services own, kept up to date by their events -------------------


class Family(Base):
    """A copy of the school's family: who is billed."""

    __tablename__ = "families"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    parents: Mapped[list] = mapped_column(JSON)  # [{id, name, email, phone}]
    students: Mapped[list] = mapped_column(JSON)  # [{id, name}]
    # An invoice is thirty days overdue: no make-up bookings.
    blocked: Mapped[bool] = mapped_column(default=False, server_default=false())


class Term(Base):
    __tablename__ = "terms"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    year_id: Mapped[str] = key()
    year_name: Mapped[str] = mapped_column(String(20))
    number: Mapped[int]
    start: Mapped[date]
    end: Mapped[date]


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("year_id", "price_group", "minutes"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    year_id: Mapped[str] = key()
    price_group: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int]
    amount: Mapped[int]


class Place(Base):
    __tablename__ = "places"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = key()
    student_name: Mapped[str] = mapped_column(String(200))
    family_id: Mapped[str] = key()
    term_id: Mapped[str] = key()
    year_id: Mapped[str] = mapped_column(String(36))
    course_id: Mapped[str] = mapped_column(String(36))
    course_cs: Mapped[str] = mapped_column(String(100))
    course_en: Mapped[str] = mapped_column(String(100))
    price_group: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int]
    total_lessons: Mapped[int]
    lessons: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))


class Teacher(Base):
    __tablename__ = "teachers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    teacher_id: Mapped[str] = key()
    term_id: Mapped[str] = mapped_column(String(36))
    course_id: Mapped[str] = mapped_column(String(36))
    course_cs: Mapped[str] = mapped_column(String(100))
    course_kind: Mapped[str] = mapped_column(String(10))
    date: Mapped[Day] = mapped_column(index=True)
    start: Mapped[int]
    minutes: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20))
    marks: Mapped[list] = mapped_column(JSON)  # one per student; null is not marked


# --- instruments ---------------------------------------------------------------------------


class Instrument(Base):
    __tablename__ = "instruments"
    id: Mapped[str] = pk()
    number: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[str] = mapped_column(String(20))  # violin | cello | flute | guitar
    size: Mapped[str] = mapped_column(String(10), default="")
    condition: Mapped[str] = mapped_column(String(200), default="")
    in_repair: Mapped[bool] = mapped_column(default=False)


class Rental(Base):
    """One instrument, one student, one term. A rental kept on is a new row."""

    __tablename__ = "rentals"
    id: Mapped[str] = pk()
    instrument_id: Mapped[str] = key()
    student_id: Mapped[str] = key()
    family_id: Mapped[str] = key()
    term_id: Mapped[str] = key()
    start_date: Mapped[date]
    renewed_from_id: Mapped[str | None] = mapped_column(String(36))
    renewed: Mapped[bool] = mapped_column(default=False)
    returned_on: Mapped[date | None]
    return_good: Mapped[bool | None]
    return_note: Mapped[str] = mapped_column(String(200), default="")
    deposit_returned_on: Mapped[date | None]


class Charge(Base):
    """A fixed amount waiting for an invoice: rent or deposit."""

    __tablename__ = "charges"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = key()
    term_id: Mapped[str] = key()
    kind: Mapped[str] = mapped_column(String(10))  # rent | deposit
    amount: Mapped[int]
    student_name: Mapped[str] = mapped_column(String(200))
    instrument_number: Mapped[str] = mapped_column(String(20))


class Credit(Base):
    """Money the school owes a family: for a lesson, or added by hand."""

    __tablename__ = "credits"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = key()
    kind: Mapped[str] = mapped_column(String(10))  # lesson | manual
    place_id: Mapped[str | None] = mapped_column(String(36))
    lesson_date: Mapped[date | None]
    amount: Mapped[int | None]  # manual only; a lesson's value comes from its place
    reason: Mapped[str] = mapped_column(String(200), default="")
    # Used up by an invoice, or moved to the to-pay-back list.
    invoice_id: Mapped[str | None] = mapped_column(String(36), index=True)
    paid_out: Mapped[bool] = mapped_column(default=False)


# --- invoices and money --------------------------------------------------------------------


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = key()
    term_id: Mapped[str] = key()
    kind: Mapped[str] = mapped_column(String(10))  # term | extra
    status: Mapped[str] = mapped_column(String(10))  # draft | issued | paid | cancelled
    number: Mapped[str | None] = mapped_column(String(12), unique=True)
    issued_on: Mapped[date | None]
    due_on: Mapped[date | None]
    total: Mapped[int] = mapped_column(default=0)
    # The invoice keeps its own copy of who and what, for ten years.
    customer: Mapped[dict] = mapped_column(JSON)  # {name, parents, language}
    issuer: Mapped[dict | None] = mapped_column(JSON)
    paid_on: Mapped[date | None]
    reminded_on: Mapped[date | None]
    cancelled_on: Mapped[date | None]
    correction_number: Mapped[str | None] = mapped_column(String(12), unique=True)


class Line(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = key()
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    # course | discount | rent | deposit | credit | remainder
    text_cs: Mapped[str] = mapped_column(String(300))
    text_en: Mapped[str] = mapped_column(String(300))
    amount: Mapped[int]
    source_id: Mapped[str | None] = mapped_column(String(36), index=True)


class Counter(Base):
    """The last number used in a series and year. Numbers have no gaps."""

    __tablename__ = "counters"
    series: Mapped[str] = mapped_column(String(2), primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[int]


class PayBack(Base):
    """Money to send back to a family by bank, by hand."""

    __tablename__ = "pay_backs"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = key()
    family_name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int]
    reason: Mapped[str] = mapped_column(String(300))
    invoice_id: Mapped[str | None] = mapped_column(String(36))
    created_on: Mapped[date]
    paid_on: Mapped[date | None]
    paid_by: Mapped[str] = mapped_column(String(254), default="")


class BankRow(Base):
    """One line of a bank statement."""

    __tablename__ = "bank_rows"
    id: Mapped[str] = pk()
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    date: Mapped[Day]
    amount: Mapped[int]  # in hellers
    currency: Mapped[str] = mapped_column(String(3))
    variable_symbol: Mapped[str] = mapped_column(String(20), default="")
    account_name: Mapped[str] = mapped_column(String(200), default="")
    message: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10))  # matched | open | assigned | closed
    reason: Mapped[str] = mapped_column(String(30), default="")
    invoice_id: Mapped[str | None] = mapped_column(String(36), index=True)
    note: Mapped[str] = mapped_column(String(300), default="")
    resolved_by: Mapped[str] = mapped_column(String(254), default="")


class CardPayment(Base):
    __tablename__ = "card_payments"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = key()
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))  # started | paid | failed


class SummerPayment(Base):
    """The card payment for one summer booking, under the booking's id. There is no invoice."""

    __tablename__ = "summer_payments"
    id: Mapped[str] = pk()
    course_id: Mapped[str] = mapped_column(String(36))
    course_start: Mapped[date]
    amount: Mapped[int]
    parent_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    child_name: Mapped[str] = mapped_column(String(201))
    family_id: Mapped[str | None] = mapped_column(String(36), index=True)
    held_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # started | paid | failed | refunded | refund_due (the card refund failed)
    status: Mapped[str] = mapped_column(String(10))
    paid_on: Mapped[date | None]
    refunded_on: Mapped[date | None]
    pay_back_id: Mapped[str | None] = mapped_column(String(36))


# --- teachers' pay -------------------------------------------------------------------------


class Rate(Base):
    __tablename__ = "rates"
    teacher_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    individual: Mapped[int]  # CZK for one hour
    group: Mapped[int]


class MonthClose(Base):
    __tablename__ = "month_closes"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    closed_on: Mapped[date]
    rows: Mapped[list] = mapped_column(JSON)  # the figures, frozen
