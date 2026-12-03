"""A family's data in messages: what the export holds and what erasure removes, the
outbox files included."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush_common import erasure
from songthrush_common.auth import require_service
from songthrush_common.db import SessionDep

from . import rules
from .email import EmailSender
from .models import Contact, Enrolment, Message, SwitchedOff
from .sms import SmsSender

# Every table is one or the other; a test fails when a new one is in neither.
FAMILY_TABLES = frozenset({"contacts", "enrolments", "switched_off", "messages"})
OTHER_TABLES = frozenset(
    {"teachers", "bulk_emails", "outbox", "inbox", "erased_families", "alembic_version"}
)


def messages_of(session: Session, family_id: uuid.UUID) -> list[Message]:
    """The family's messages. Sign-in rows from events that did not name the family are
    its own when sent to an address it used that no other family's contact or message
    uses."""
    own = list(session.scalars(select(Message).where(Message.family_id == family_id)))
    addresses = {m.to_address for m in own if m.channel == "email"}
    contact = session.get(Contact, family_id)
    if contact is not None:
        addresses.add(contact.email)
    others = set(
        session.scalars(
            select(Contact.email).where(
                Contact.family_id != family_id, Contact.email.in_(addresses)
            )
        )
    )
    others |= set(
        session.scalars(
            select(Message.to_address).where(
                Message.family_id.is_not(None),
                Message.family_id != family_id,
                Message.to_address.in_(addresses),
            )
        )
    )
    unnamed = session.scalars(
        select(Message).where(
            Message.family_id.is_(None),
            Message.kind == rules.SIGNIN_LINK,
            Message.to_address.in_(addresses - others),
        )
    )
    return sorted([*own, *unnamed], key=lambda m: (m.created_at, str(m.id)))


def _export_message(message: Message) -> dict:
    row = erasure.record(message, without=("attempts", "next_attempt_at"))
    # A sign-in link's text holds its token.
    if message.kind == rules.SIGNIN_LINK:
        row["body"] = None
    return row


def export(session: Session, family_id: uuid.UUID) -> dict:
    contacts = session.scalars(select(Contact).where(Contact.family_id == family_id))
    enrolments = session.scalars(
        select(Enrolment)
        .where(Enrolment.family_id == family_id)
        .order_by(Enrolment.term_end, Enrolment.enrolment_id)
    )
    off = session.scalars(
        select(SwitchedOff)
        .where(SwitchedOff.family_id == family_id)
        .order_by(SwitchedOff.channel, SwitchedOff.category)
    )
    return {
        "contacts": erasure.records(contacts),
        "enrolments": erasure.records(enrolments),
        "switched_off": erasure.records(off),
        "messages": [_export_message(m) for m in messages_of(session, family_id)],
    }


def erase(
    session: Session, family_id: uuid.UUID, email_sender: EmailSender, sms_sender: SmsSender
) -> None:
    """Rows first (the delete waits for a transaction that is sending one), then their
    files; if a file cannot be removed nothing is committed and it is tried again."""
    erasure.mark_erased(session, family_id)
    ids = [message.id for message in messages_of(session, family_id)]
    gone = session.execute(
        delete(Message).where(Message.id.in_(ids)).returning(Message.id, Message.channel)
    ).all()
    for model in (Contact, Enrolment, SwitchedOff):
        session.execute(delete(model).where(model.family_id == family_id))
    for message_id, channel in gone:
        (sms_sender if channel == "sms" else email_sender).erase(message_id)


router = APIRouter()


@router.get("/internal/families/{family_id}/export", dependencies=[Depends(require_service)])
def export_family(family_id: uuid.UUID, session: SessionDep):
    return export(session, family_id)
