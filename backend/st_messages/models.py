import datetime as dt
import uuid

from sqlalchemy import String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Contact(Base):
    __tablename__ = "contact"
    family_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str]
    language: Mapped[str] = mapped_column(String(2))


class Preference(Base):
    __tablename__ = "preference"
    family_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    enabled: Mapped[bool]


class Enrolment(Base):
    __tablename__ = "enrolment"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    teacher_id: Mapped[str] = mapped_column(String(36))
    course_id: Mapped[str] = mapped_column(String(36))
    term_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(10))


class Term(Base):
    __tablename__ = "term"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ends: Mapped[dt.date]


class Message(Base):
    """What is to be sent and what was sent."""
    __tablename__ = "message"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    at: Mapped[dt.datetime]
    family_id: Mapped[str | None] = mapped_column(String(36), index=True)
    channel: Mapped[str] = mapped_column(String(5))  # email | sms
    category: Mapped[str] = mapped_column(String(20))
    to: Mapped[str]
    subject: Mapped[str] = mapped_column(default="")
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[dt.datetime | None]
