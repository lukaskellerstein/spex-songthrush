import uuid
from datetime import date

from sqlalchemy import CheckConstraint, String, UniqueConstraint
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
