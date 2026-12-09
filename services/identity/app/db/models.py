import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.db import new_metadata
from common.models import Shared, new_id


class Base(DeclarativeBase):
    metadata = new_metadata()


shared = Shared(Base)


class Account(Base):
    __tablename__ = "account"
    __table_args__ = (
        # Emails are stored lower-case. One person may be both a parent and staff.
        UniqueConstraint("kind", "email", name="uq_account_kind_email"),
        CheckConstraint("kind IN ('parent', 'staff')", name="kind"),
        CheckConstraint("role IN ('parent', 'teacher', 'office', 'director')", name="role"),
        CheckConstraint("kind <> 'parent' OR password_hash IS NULL", name="parents_no_password"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String(2), default="cs")
    password_hash: Mapped[str | None] = mapped_column(String)
    family_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    disabled: Mapped[bool] = mapped_column(default=False)


class LoginSession(Base):
    __tablename__ = "session"

    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SignInLink(Base):
    __tablename__ = "sign_in_link"

    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE")
    )
    application_id: Mapped[uuid.UUID | None]
    signup_id: Mapped[uuid.UUID | None]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FailedAttempt(Base):
    __tablename__ = "failed_attempt"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
