"""Tables every service has. Each service adds them to its own metadata."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, Identity, String, Table, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Session

from common import clock


def new_id() -> uuid.UUID:
    return uuid.uuid4()


class Shared:
    def __init__(self, base: type[DeclarativeBase]) -> None:
        meta = base.metadata
        self.outbox = Table(
            "outbox_event",
            meta,
            Column("seq", BigInteger, Identity(), primary_key=True),
            Column("id", UUID(as_uuid=True), nullable=False, unique=True),
            Column("name", String, nullable=False),
            Column("data", JSONB, nullable=False),
            Column("object_key", String),
            Column("occurred_at", DateTime(timezone=True), nullable=False),
            Column("sent_at", DateTime(timezone=True)),
        )
        self.processed = Table(
            "processed_event",
            meta,
            Column("id", String, primary_key=True),
            Column("processed_at", DateTime(timezone=True), nullable=False),
        )
        self.versions = Table(
            "object_version",
            meta,
            Column("object_key", String, primary_key=True),
            Column("version", BigInteger, nullable=False),
        )
        # Ids, amounts and marks only: never names, contacts or free text (research R18).
        self.audit = Table(
            "audit_entry",
            meta,
            Column("seq", BigInteger, Identity(), primary_key=True),
            Column("who", String, nullable=False),
            Column("at", DateTime(timezone=True), nullable=False),
            Column("what", Text, nullable=False),
            Column("object_id", String, nullable=False),
            Column("before", JSONB),
            Column("after", JSONB),
        )

    def record(
        self,
        session: Session,
        who: str,
        what: str,
        object_id: object,
        before: Any = None,
        after: Any = None,
        at: datetime | None = None,
    ) -> None:
        session.execute(
            self.audit.insert().values(
                who=who,
                at=at or clock.now(),
                what=what,
                object_id=str(object_id),
                before=before,
                after=after,
            )
        )
