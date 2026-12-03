"""One message to a family, in its language and only if it wants it."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ContactCopy, Preference
from app.domain import preferences
from app.domain.send import queue


def contacts_of(session: Session, family_id: uuid.UUID | str) -> ContactCopy:
    family = session.get(ContactCopy, uuid.UUID(str(family_id)))
    if family is None:
        # The family event has not arrived yet; delivery is tried again.
        raise LookupError("contacts not known yet")
    return family


def choices(session: Session, family_id: uuid.UUID) -> dict[str, bool]:
    rows = session.scalars(select(Preference).where(Preference.family_id == family_id))
    return {p.topic: p.on for p in rows}


def email(
    session: Session, family: ContactCopy, topic: str, key: str, subject: str, body: str
) -> None:
    wanted = preferences.wanted(topic, choices(session, family.family_id))
    for contact in family.contacts:
        queue(
            session,
            key=f"{key}-{contact['email']}",
            channel="email",
            topic=topic,
            language=family.language,
            recipient=contact["email"],
            subject=subject,
            body=body,
            family_id=family.family_id,
            wanted=wanted,
        )


def sms(session: Session, family: ContactCopy, topic: str, key: str, text: str) -> None:
    wanted = preferences.wanted(topic, choices(session, family.family_id))
    for contact in family.contacts:
        if contact.get("phone"):
            queue(
                session,
                key=f"{key}-{contact['phone']}",
                channel="sms",
                topic=topic,
                language=family.language,
                recipient=contact["phone"],
                subject="",
                body=text,
                family_id=family.family_id,
                wanted=wanted,
            )


def email_once(
    session: Session,
    family: ContactCopy,
    topic: str,
    key: str,
    recipients: str,
    subject: str,
    body: str,
) -> None:
    queue(
        session,
        key=key,
        channel="email",
        topic=topic,
        language=family.language,
        recipient=recipients,
        subject=subject,
        body=body,
        family_id=family.family_id,
        wanted=preferences.wanted(topic, choices(session, family.family_id)),
    )
