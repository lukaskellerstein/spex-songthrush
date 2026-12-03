import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from common.db import new_metadata
from common.models import Shared, new_id


class Base(DeclarativeBase):
    metadata = new_metadata()


shared = Shared(Base)


class Message(Base):
    __tablename__ = "message"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    # The same key is only ever sent once.
    key: Mapped[str] = mapped_column(String, unique=True)
    channel: Mapped[str] = mapped_column(String)  # email, sms
    family_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    topic: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String(2))
    recipient: Mapped[str] = mapped_column(String)
    subject: Mapped[str] = mapped_column(String, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String, index=True)  # pending, written, skipped, failed
    error: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ContactCopy(Base):
    __tablename__ = "contact_copy"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(String(2))
    contacts: Mapped[list[dict[str, str]]] = mapped_column(JSONB)  # name, email, phone
