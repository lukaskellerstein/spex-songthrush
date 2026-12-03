"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid
from datetime import date, datetime

from sqlalchemy.orm import Mapped, mapped_column

from songthrush_common.db import Base


class Contact(Base):
    """Projection of `school.family_changed`: the parent a family's messages go to."""

    __tablename__ = "contacts"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str]
    name: Mapped[str]  # the parent's
    language: Mapped[str]  # cs | en
    version: Mapped[int]  # of school.family_changed
    phone: Mapped[str] = mapped_column(default="")
    family_name: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="active")  # active | left


class Enrolment(Base):
    """Projection of `school.enrolment_changed`: who a bulk email can be aimed at."""

    __tablename__ = "enrolments"

    enrolment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    family_id: Mapped[uuid.UUID]
    teacher_id: Mapped[uuid.UUID]
    course_id: Mapped[uuid.UUID]
    course_name_cs: Mapped[str]
    term_end: Mapped[date]
    status: Mapped[str]  # active | ended
    instrument: Mapped[str | None]  # individual lessons only
    version: Mapped[int]


class Teacher(Base):
    """Projection of `identity.account_changed` for teachers: their names."""

    __tablename__ = "teachers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # the account's
    name: Mapped[str]
    version: Mapped[int]


class SwitchedOff(Base):
    """One message category a family does not want on one channel (PRD A21).

    No row means on.
    """

    __tablename__ = "switched_off"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(primary_key=True)  # email | sms
    category: Mapped[str] = mapped_column(primary_key=True)


class Message(Base):
    """Every message, first queued here and then delivered by the `send` job; the sent log."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # delivery.message_id
    channel: Mapped[str]  # email | sms
    kind: Mapped[str]
    family_id: Mapped[uuid.UUID | None]  # none for a sign-in link of an older event
    to_name: Mapped[str]
    to_address: Mapped[str]  # email address or phone number
    subject: Mapped[str]  # empty for SMS
    body: Mapped[str]  # a sign-in link's is erased once sent or expired
    created_at: Mapped[datetime]  # of the event; names the file
    expires_at: Mapped[datetime | None]
    status: Mapped[str]  # queued | sent | expired
    attempts: Mapped[int]  # that failed
    next_attempt_at: Mapped[datetime]
    sent_at: Mapped[datetime | None]


class BulkEmail(Base):
    """An email the office wrote to many families; its id makes sending it once."""

    __tablename__ = "bulk_emails"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # chosen by the sender
    target: Mapped[str]  # school | teacher | course | instrument
    target_id: Mapped[uuid.UUID | None]
    instrument: Mapped[str | None]  # of target "instrument"
    subject_cs: Mapped[str]
    body_cs: Mapped[str]
    subject_en: Mapped[str | None]
    body_en: Mapped[str | None]
    sent_by: Mapped[uuid.UUID]
    sent_at: Mapped[datetime]
    recipients: Mapped[int]
