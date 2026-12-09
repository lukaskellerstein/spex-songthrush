from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from st_common.db import make_base, new_id

Base = make_base()


def pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


# --- copies of what the school tells us ------------------------------------------------------

class Term(Base):
    __tablename__ = "terms"
    id: Mapped[str] = pk()
    school_year: Mapped[str] = mapped_column(String(9))
    number: Mapped[int]
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class Family(Base):
    __tablename__ = "families"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    address: Mapped[str] = mapped_column(String(300), default="")
    left_on: Mapped[date | None] = mapped_column(Date)
    blocked: Mapped[bool] = mapped_column(default=False)


class Child(Base):
    __tablename__ = "children"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(200))
    birth_date: Mapped[date | None] = mapped_column(Date)


class Teacher(Base):
    __tablename__ = "teachers"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(default=True)


class Enrolment(Base):
    __tablename__ = "enrolments"
    id: Mapped[str] = pk()
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    child_id: Mapped[str] = mapped_column(String(36))
    child_name: Mapped[str] = mapped_column(String(200))
    term_id: Mapped[str] = mapped_column(String(36), index=True)
    price_code: Mapped[str] = mapped_column(String(30))
    course: Mapped[dict] = mapped_column(JSON)
    lessons_total: Mapped[int]
    lessons_billable: Mapped[int]
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)


class LessonRecord(Base):
    __tablename__ = "lesson_records"
    id: Mapped[str] = pk()
    version: Mapped[int]
    deleted: Mapped[bool]
    term_id: Mapped[str] = mapped_column(String(36), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    duration: Mapped[int]
    teacher_id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(10))
    course: Mapped[dict] = mapped_column(JSON)
    cancelled: Mapped[bool]
    marked: Mapped[bool]
    original_lesson_id: Mapped[str | None] = mapped_column(String(36), index=True)
    marks: Mapped[list] = mapped_column(JSON)


# --- money ----------------------------------------------------------------------------------

class Price(Base):
    __tablename__ = "prices"
    school_year: Mapped[str] = mapped_column(String(9), primary_key=True)
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    amount: Mapped[int]


class Rate(Base):
    """A teacher's pay for one hour."""
    __tablename__ = "rates"
    teacher_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    individual: Mapped[int]
    group: Mapped[int]


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("year", "seq"),)
    id: Mapped[str] = pk()
    number: Mapped[str] = mapped_column(String(12), unique=True)
    year: Mapped[int]
    seq: Mapped[int]
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    term_id: Mapped[str] = mapped_column(String(36), index=True)
    term_label: Mapped[str] = mapped_column(String(20))
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    total: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="issued", index=True)  # issued, paid, cancelled
    paid_on: Mapped[date | None] = mapped_column(Date)
    reminder_sent_on: Mapped[date | None] = mapped_column(Date)
    cancel_reason: Mapped[str] = mapped_column(String(300), default="")
    # As they were on the day of issue: an invoice outlives the family's data.
    family_name: Mapped[str] = mapped_column(String(200))
    family_address: Mapped[str] = mapped_column(String(300))
    language: Mapped[str] = mapped_column(String(2))
    issuer: Mapped[dict] = mapped_column(JSON)
    lines: Mapped[list["InvoiceLine"]] = relationship(
        order_by="InvoiceLine.position", cascade="all, delete-orphan", lazy="selectin")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))  # course, discount, rent, deposit, refund
    amount: Mapped[int]
    child_id: Mapped[str] = mapped_column(String(36))
    details: Mapped[dict] = mapped_column(JSON)  # what the line is about, for both languages
    enrolment_id: Mapped[str | None] = mapped_column(String(36), index=True)
    rental_id: Mapped[str | None] = mapped_column(String(36), index=True)
    lesson_id: Mapped[str | None] = mapped_column(String(36), index=True)


class RefundPaid(Base):
    """Money back that the office paid out by hand (for a family with no next invoice)."""
    __tablename__ = "refunds_paid"
    lesson_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    child_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(36))
    amount: Mapped[int]
    paid_on: Mapped[date] = mapped_column(Date)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = pk()
    source: Mapped[str] = mapped_column(String(6))  # bank, card
    date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    variable_symbol: Mapped[str] = mapped_column(String(20))
    account_name: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(String(300))
    key: Mapped[str] = mapped_column(String(700), unique=True)
    status: Mapped[str] = mapped_column(String(10), index=True)  # matched, unmatched, dismissed
    reason: Mapped[str] = mapped_column(String(20), default="")
    note: Mapped[str] = mapped_column(String(300), default="")
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CardSession(Base):
    __tablename__ = "card_sessions"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    family_id: Mapped[str] = mapped_column(String(36))
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="open")  # open, paid, declined


class SummerCourse(Base):
    """Dates and place come from the school; price, bookings and the decision are billing's."""
    __tablename__ = "summer_courses"
    id: Mapped[str] = pk()
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[str] = mapped_column(String(5))
    end_time: Mapped[str] = mapped_column(String(5))
    room: Mapped[str] = mapped_column(String(100))
    building: Mapped[str] = mapped_column(String(100))
    price: Mapped[int | None]  # no booking until the director sets it
    confirmed_on: Mapped[date | None] = mapped_column(Date)
    cancelled_on: Mapped[date | None] = mapped_column(Date)
    cancel_reason: Mapped[str] = mapped_column(String(10), default="")  # too_few, school


class SummerBooking(Base):
    """One child's place and its card payment. The id is also the card payment's id."""
    __tablename__ = "summer_bookings"
    id: Mapped[str] = pk()
    course_id: Mapped[str] = mapped_column(ForeignKey("summer_courses.id"), index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    child_id: Mapped[str] = mapped_column(String(36))
    child_name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))  # paying, booked, declined, refund_due, refunded
    held_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_on: Mapped[date | None] = mapped_column(Date)
    refunded_on: Mapped[date | None] = mapped_column(Date)


class Instrument(Base):
    __tablename__ = "instruments"
    id: Mapped[str] = pk()
    number: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    size: Mapped[str] = mapped_column(String(10), default="")
    status: Mapped[str] = mapped_column(String(10), default="available")  # available, rented, repair, retired
    condition: Mapped[str] = mapped_column(String(300), default="")


class Rental(Base):
    __tablename__ = "rentals"
    id: Mapped[str] = pk()
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.id"), index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    child_id: Mapped[str] = mapped_column(String(36))
    child_name: Mapped[str] = mapped_column(String(200))
    term_id: Mapped[str] = mapped_column(String(36))
    rented_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)
    return_condition: Mapped[str] = mapped_column(String(10), default="")  # good, damaged
    return_note: Mapped[str] = mapped_column(String(300), default="")
    deposit_returned_on: Mapped[date | None] = mapped_column(Date)
    instrument: Mapped[Instrument] = relationship(lazy="joined")


class MonthClose(Base):
    """A closed month never changes: its numbers are kept as they were."""
    __tablename__ = "month_closes"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_by: Mapped[str] = mapped_column(String(200))
    rows: Mapped[list] = mapped_column(JSON)
