"""The send pipeline: a message is stored once per key, then written by the adapter."""

import logging
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.adapters.email import EmailSender
from app.adapters.sms import SmsSender
from app.db.models import Message
from common import clock
from common.db import Database

log = logging.getLogger("songthrush.messages")


def queue(
    session: Session,
    *,
    key: str,
    channel: str,
    topic: str,
    language: str,
    recipient: str,
    subject: str,
    body: str,
    family_id: uuid.UUID | str | None = None,
    wanted: bool = True,
) -> None:
    session.execute(
        insert(Message)
        .values(
            id=uuid.uuid4(),
            key=key,
            channel=channel,
            family_id=family_id,
            topic=topic,
            language=language,
            recipient=recipient,
            subject=subject,
            body=body,
            state="pending" if wanted else "skipped",
            created_at=clock.now(),
        )
        .on_conflict_do_nothing(index_elements=["key"])
    )


Writer = Callable[[Message], None]


def writers(email: EmailSender, sms: SmsSender) -> dict[str, Writer]:
    return {
        "email": lambda m: email.send(m.key, m.recipient, m.subject, m.body),
        "sms": lambda m: sms.send(m.key, m.recipient, m.body),
    }


def deliver_pending(db: Database, channels: dict[str, Writer]) -> int:
    """Writes what is waiting. A failure stays visible to the office, who can retry it."""
    with db.transaction() as session:
        query = (
            select(Message)
            .where(Message.state == "pending")
            .order_by(Message.created_at)
            .with_for_update(skip_locked=True)
            .limit(200)
        )
        messages = session.scalars(query).all()
        for message in messages:
            try:
                channels[message.channel](message)
                message.state, message.error = "written", None
            except Exception as error:
                log.error("message %s failed: %s", message.id, type(error).__name__)
                message.state, message.error = "failed", type(error).__name__
        return len(messages)
