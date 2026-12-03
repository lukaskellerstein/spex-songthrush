from sqlalchemy import Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from songthrush.common.db import Base


class Contact(Base):
    """How to reach a family, as school told it."""

    __tablename__ = "contacts"

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50))
    language: Mapped[str] = mapped_column(String(2))  # cs, en


class TurnedOff(Base):
    """A kind of message that a parent does not want. Every other kind is sent."""

    __tablename__ = "turned_off"

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), primary_key=True)


class Stopped(Base):
    """A family that left and whose courses ended: nothing is sent to it."""

    __tablename__ = "stopped"

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class SentMessage(Base):
    """The log. It keeps no body: a sign-in link must not be readable here."""

    __tablename__ = "sent_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # the event id
    kind: Mapped[str] = mapped_column(String(40))
    channel: Mapped[str] = mapped_column(String(10))  # email, sms
    account_id: Mapped[str] = mapped_column(String(36))
    to: Mapped[str] = mapped_column("recipient", String(254))
    language: Mapped[str] = mapped_column(String(2))
    subject: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[float] = mapped_column(Float)
