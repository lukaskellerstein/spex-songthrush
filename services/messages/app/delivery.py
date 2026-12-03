"""Queueing a message and delivering what is queued.

A message is first a row of `messages`, written in the transaction of whatever caused it;
only the `send` job hands it to a sender, and tries again until that works.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.consumer import retry_delay

from . import rules
from .email import Email, EmailSender
from .models import Message
from .sms import Sms, SmsSender

log = logging.getLogger("songthrush.delivery")

BATCH = 50


def message_id(source_id: uuid.UUID, channel: str, family_id: uuid.UUID | None) -> uuid.UUID:
    """One id per cause (event or bulk email), channel and family."""
    return uuid.uuid5(source_id, f"{channel}:{family_id or ''}")


def queue(
    session: Session,
    *,
    source_id: uuid.UUID,
    channel: str,
    kind: str,
    family_id: uuid.UUID | None,
    to_name: str,
    to_address: str,
    subject: str,
    body: str,
    created_at: datetime,
    expires_at: datetime | None = None,
) -> None:
    """Add the message unless it is already there, so nothing is ever queued twice."""
    # A sign-in link's id never names the family: events used not to carry it.
    named = None if kind == rules.SIGNIN_LINK else family_id
    session.execute(
        insert(Message)
        .values(
            id=message_id(source_id, channel, named),
            channel=channel,
            kind=kind,
            family_id=family_id,
            to_name=to_name,
            to_address=to_address,
            subject=subject,
            body=body,
            created_at=created_at,
            expires_at=expires_at,
            status="queued",
            attempts=0,
            next_attempt_at=clock.now(),
        )
        .on_conflict_do_nothing(index_elements=[Message.id])
    )


def _send(message: Message, email_sender: EmailSender, sms_sender: SmsSender) -> None:
    if message.channel == "sms":
        sms_sender.send(Sms(message.id, message.created_at, message.to_address, message.body))
        return
    email_sender.send(
        Email(
            id=message.id,
            created_at=message.created_at,
            to_address=message.to_address,
            to_name=message.to_name,
            subject=message.subject,
            body=message.body,
        )
    )


def _finish(message: Message, status: str) -> None:
    message.status = status
    if message.kind == rules.SIGNIN_LINK:
        message.body = ""  # it holds the token


def send_due(session: Session, email_sender: EmailSender, sms_sender: SmsSender) -> None:
    """Deliver a batch of what is due, the longest waiting first.

    One that fails stays queued and waits; the others still go. If the transaction is lost
    after a file was written, the next run writes the same file again (same id).
    """
    due = session.scalars(
        select(Message)
        .where(Message.status == "queued", Message.next_attempt_at <= clock.now())
        .order_by(Message.next_attempt_at, Message.created_at, Message.id)
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    ).all()
    for message in due:
        if rules.expired(message.expires_at, clock.now()):
            _finish(message, "expired")
            continue
        try:
            _send(message, email_sender, sms_sender)
        except Exception as error:
            message.attempts += 1
            delay = retry_delay(message.attempts)
            message.next_attempt_at = clock.now() + timedelta(seconds=delay)
            # The type only: the text of an error may quote the message (sign-in links).
            log.warning(
                "sending %s %s failed (attempt %s, retry in %ss): %s",
                message.channel,
                message.id,
                message.attempts,
                delay,
                type(error).__name__,
            )
            continue
        message.sent_at = clock.now()
        _finish(message, "sent")
