import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from songthrush_common import clock
from songthrush_common.db import Base, UuidPk


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        Index(
            "uq_accounts_staff_email",
            "email",
            unique=True,
            postgresql_where=text("role <> 'parent'"),
        ),
        Index(
            "uq_accounts_parent_family",
            "family_id",
            unique=True,
            postgresql_where=text("role = 'parent'"),
        ),
    )

    id: Mapped[UuidPk]
    email: Mapped[str]  # always lower-case
    name: Mapped[str]
    role: Mapped[str]
    family_id: Mapped[uuid.UUID | None]  # parents only
    language: Mapped[str | None]  # parents only: cs | en
    password_hash: Mapped[str | None]  # staff only
    active: Mapped[bool] = mapped_column(default=True)
    version: Mapped[int] = mapped_column(default=0)  # of identity.account_changed
    family_version: Mapped[int | None]  # last school.family_changed applied
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class LoginSession(Base):
    __tablename__ = "sessions"

    id: Mapped[UuidPk]
    token_hash: Mapped[str] = mapped_column(unique=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    expires_at: Mapped[datetime]


class SigninLink(Base):
    __tablename__ = "signin_links"

    id: Mapped[UuidPk]
    token_hash: Mapped[str] = mapped_column(unique=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class RateEvent(Base):
    """One counted attempt for a key such as `password:email:a@b.cz`."""

    __tablename__ = "rate_events"
    __table_args__ = (Index("ix_rate_events_key", "key", "created_at"),)

    id: Mapped[UuidPk]
    key: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
