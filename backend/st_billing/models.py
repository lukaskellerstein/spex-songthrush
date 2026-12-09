import datetime as dt
import uuid

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def pk():
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


# ---------- copies of what other services tell us ----------

class Family(Base):
    __tablename__ = "family"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str]
    email: Mapped[str]
    language: Mapped[str] = mapped_column(String(2))
    blocked: Mapped[bool] = mapped_column(default=False)


class Term(Base):
    __tablename__ = "term"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    year_id: Mapped[str] = mapped_column(String(36))
    year_name: Mapped[str]
    number: Mapped[int]
    starts: Mapped[dt.date]
    ends: Mapped[dt.date]


class Enrolment(Base):
    __tablename__ = "enrolment"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    student_id: Mapped[str] = mapped_column(String(36))
    student_name: Mapped[str]
    term_id: Mapped[str] = mapped_column(String(36), index=True)
    year_id: Mapped[str] = mapped_column(String(36))
    course_name_cs: Mapped[str]
    course_name_en: Mapped[str]
    price_code: Mapped[str] = mapped_column(String(30))
    total_lessons: Mapped[int]
    billable_lessons: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))


class LessonFact(Base):
    __tablename__ = "lesson_fact"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    teacher_id: Mapped[str] = mapped_column(String(36))
    teacher_name: Mapped[str]
    date: Mapped[dt.date] = mapped_column(index=True)
    minutes: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))  # individual | group
    state: Mapped[str] = mapped_column(String(10))  # unmarked | taught | cancelled


# ---------- billing's own ----------

class Price(Base):
    __tablename__ = "price"
    year_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    amount: Mapped[int]


class Counter(Base):
    __tablename__ = "invoice_counter"
    year: Mapped[int] = mapped_column(primary_key=True)
    last: Mapped[int] = mapped_column(default=0)


class Invoice(Base):
    __tablename__ = "invoice"
    __table_args__ = (UniqueConstraint("year", "seq"),)
    id: Mapped[str] = pk()
    number: Mapped[str] = mapped_column(String(12), unique=True)
    year: Mapped[int]
    seq: Mapped[int]
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    family_name: Mapped[str]  # as it was when issued; kept ten years
    family_email: Mapped[str]
    language: Mapped[str] = mapped_column(String(2))
    term_id: Mapped[str] = mapped_column(String(36))
    term_label: Mapped[str]
    issued: Mapped[dt.date]
    due: Mapped[dt.date]
    total: Mapped[int]
    paid_on: Mapped[dt.date | None]
    reminded_on: Mapped[dt.date | None]


class Line(Base):
    __tablename__ = "invoice_line"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoice.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # course discount rent deposit refund
    text_cs: Mapped[str]
    text_en: Mapped[str]
    amount: Mapped[int]
    term_id: Mapped[str] = mapped_column(String(36))
    ref: Mapped[str | None] = mapped_column(String(36), index=True)  # enrolment or rental
    term_price: Mapped[int | None]
    total_lessons: Mapped[int | None]


class Refund(Base):
    __tablename__ = "refund"
    lesson_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    enrolment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    date: Mapped[dt.date]
    invoice_id: Mapped[str | None] = mapped_column(String(36))
    paid_by_hand_on: Mapped[dt.date | None]


class Payment(Base):
    __tablename__ = "payment"
    id: Mapped[str] = pk()
    source: Mapped[str] = mapped_column(String(5))  # bank | card
    key: Mapped[str] = mapped_column(String(64), unique=True)
    date: Mapped[dt.date]
    amount: Mapped[str] = mapped_column(String(20))  # exactly as received
    currency: Mapped[str] = mapped_column(String(3))
    vs: Mapped[str] = mapped_column(String(20))
    account_name: Mapped[str]
    message: Mapped[str]
    status: Mapped[str] = mapped_column(String(10))  # matched | unmatched | dismissed
    invoice_id: Mapped[str | None] = mapped_column(String(36), index=True)
    note: Mapped[str] = mapped_column(default="")


class CardSession(Base):
    __tablename__ = "card_session"
    id: Mapped[str] = pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoice.id"))
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(8), default="open")


class SummerPayment(Base):
    """A card payment for a summer course booking: money with no invoice."""
    __tablename__ = "summer_payment"
    booking_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    family_name: Mapped[str]
    email: Mapped[str]
    amount: Mapped[int]
    expires: Mapped[dt.datetime]
    status: Mapped[str] = mapped_column(String(10))  # open declined paid returning refunded
    paid_on: Mapped[dt.date | None]
    refunded_on: Mapped[dt.date | None]


class Instrument(Base):
    __tablename__ = "instrument"
    id: Mapped[str] = pk()
    number: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    size: Mapped[str] = mapped_column(default="")
    condition: Mapped[str] = mapped_column(default="")
    in_repair: Mapped[bool] = mapped_column(default=False)


class Rental(Base):
    __tablename__ = "rental"
    id: Mapped[str] = pk()
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instrument.id"), index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    student_id: Mapped[str] = mapped_column(String(36))
    student_name: Mapped[str]
    from_term_id: Mapped[str] = mapped_column(String(36))
    replaces_id: Mapped[str | None] = mapped_column(String(36))  # swapped for another of its kind
    started: Mapped[dt.date]
    returned_on: Mapped[dt.date | None]
    return_condition: Mapped[str] = mapped_column(default="")
    returned_good: Mapped[bool | None]
    deposit_invoice_id: Mapped[str | None] = mapped_column(String(36))
    deposit_returned_on: Mapped[dt.date | None]


class Rate(Base):
    __tablename__ = "rate"
    teacher_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    individual: Mapped[int]
    group: Mapped[int]


class ClosedMonth(Base):
    __tablename__ = "closed_month"
    year: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(primary_key=True)
    closed_on: Mapped[dt.date]
    rows: Mapped[list] = mapped_column(JSON)  # frozen copy: a closed month never changes
