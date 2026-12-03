from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "account"
    # A person may be a parent and also work here: one account of each kind.
    __table_args__ = (UniqueConstraint("email", "is_parent"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str]
    name: Mapped[str]
    role: Mapped[str] = mapped_column(String(10))
    is_parent: Mapped[bool] = mapped_column(Boolean)
    password_hash: Mapped[str | None]
    family_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    language: Mapped[str] = mapped_column(String(2), default="cs")
    active: Mapped[bool] = mapped_column(default=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]


class Token(Base):
    """Sessions and one-time sign-in links; only hashes are stored."""
    __tablename__ = "token"
    hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # session | link
    account_id: Mapped[str] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime]
