"""The parent of a public application proves the email address with a one-time link (R4)."""

import uuid

from sqlalchemy.orm import Session

from app.db.links import send_link
from app.db.models import shared
from common import events
from common.events import Event


def submitted(public_url: str):
    def application_submitted(session: Session, event: Event) -> None:
        data = event.data
        send_link(
            session,
            public_url,
            data["email"],
            data["language"],
            application_id=uuid.UUID(data["application_id"]),
        )

    return application_submitted


def confirmed(session: Session, application_id: uuid.UUID) -> None:
    events.publish(
        session, shared, "application_email_confirmed", {"application_id": application_id}
    )
