"""The email about an offered place, in the family's language (FR-012)."""

import uuid

from sqlalchemy.orm import Session

from app.db.models import ContactCopy
from app.domain.send import queue
from app.domain.templates import WEEKDAYS, render
from common.events import Event


def handler(public_url: str):
    def place_offered(session: Session, event: Event) -> None:
        data = event.data
        family = session.get(ContactCopy, uuid.UUID(data["family_id"]))
        if family is None:
            # The family event has not arrived yet; delivery is tried again.
            raise LookupError("contacts not known yet")
        language = family.language
        subject, body = render(
            "offer",
            language,
            {
                "child": data["child"],
                "course": data[f"course_{language}"],
                "weekday": WEEKDAYS[language][data["weekday"]],
                "start": data["start"],
                "teacher": data["teacher"],
                "link": public_url,
            },
        )
        for contact in family.contacts:
            queue(
                session,
                key=f"offer-{event.id}-{contact['email']}",
                channel="email",
                topic="offer",
                language=language,
                recipient=contact["email"],
                subject=subject,
                body=body,
                family_id=family.family_id,
            )

    return place_offered
