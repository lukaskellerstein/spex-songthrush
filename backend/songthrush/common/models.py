"""Tables that every service has in its own database."""

from typing import Any

from sqlalchemy import JSON, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from songthrush.common.db import Base


class OutboxEvent(Base):
    """An event that is saved but not yet published."""

    __tablename__ = "event_outbox"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    subject: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[float] = mapped_column(Float)


class InboxEvent(Base):
    """An event that a consumer has already handled."""

    __tablename__ = "event_inbox"

    consumer: Mapped[str] = mapped_column(String(200), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class RevokedSessions(Base):
    """Sessions of an account issued before this time are refused."""

    __tablename__ = "revoked_sessions"

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revoked_before: Mapped[float] = mapped_column(Float)
