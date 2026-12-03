"""Events messages listens to."""

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from . import rules
from .email import Email, EmailSender
from .models import Contact


class ContactMissing(Exception):
    """The family's contact has not arrived yet: the event is retried until it has."""


def family_changed(session: Session, envelope: Envelope) -> None:
    """A newer version of the family wins; older and repeated ones are ignored."""
    data = envelope.data
    family_id = uuid.UUID(data["family_id"])
    version = int(data["version"])
    contact = session.get(Contact, family_id, with_for_update=True)
    if contact is None:
        contact = Contact(family_id=family_id)
        session.add(contact)
    elif version <= contact.version:
        return
    contact.email = data["email"]
    contact.name = data.get("parent_name") or data["name"]
    contact.language = data["language"]
    contact.version = version


def subscriptions(sender: EmailSender, public_url: str) -> list[Subscription]:
    def send(envelope: Envelope, address: str, name: str, subject: str, body: str) -> None:
        # The id comes from the event, so a redelivery rewrites the same file.
        sender.send(
            Email(
                id=envelope.id,
                created_at=envelope.occurred_at,
                to_address=address,
                to_name=name,
                subject=subject,
                body=body,
            )
        )

    def signin_link_requested(session: Session, envelope: Envelope) -> None:
        # Sign-in links always go (PRD A21): no preference is consulted.
        data = envelope.data
        subject, body = rules.signin_link_email(
            data["language"], data["name"], data["url"], datetime.fromisoformat(data["expires_at"])
        )
        send(envelope, data["email"], data["name"], subject, body)

    def trial_invited(session: Session, envelope: Envelope) -> None:
        data = envelope.data
        contact = session.get(Contact, uuid.UUID(data["family_id"]))
        if contact is None:
            raise ContactMissing
        subject, body = rules.trial_email(
            contact.language,
            contact.name,
            student_name=data["student_name"],
            course_name=data["course_name"],
            teacher_name=data["teacher_name"],
            starts_at=datetime.fromisoformat(data["starts_at"]),
            minutes=data["minutes"],
            room=data["room"],
            building=data["building"],
            url=f"{public_url.rstrip('/')}/family",
        )
        send(envelope, contact.email, contact.name, subject, body)

    return [
        Subscription("identity.signin_link_requested", signin_link_requested),
        Subscription("school.family_changed", family_changed),
        Subscription("school.trial_invited", trial_invited),
    ]
