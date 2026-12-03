"""The one-time sign-in link. It is written at once and never stored (research R3)."""

import uuid

from sqlalchemy.orm import Session

from app.adapters.email import EmailSender
from app.db.models import Message
from app.domain.templates import render
from common import clock
from common.events import Event


def handler(email: EmailSender):
    def signin_link_requested(session: Session, event: Event) -> None:
        data = event.data
        subject, body = render("sign_in", data["language"], {"link": data["link"]})
        message = Message(
            id=uuid.uuid4(),
            key=f"signin-{event.id}",
            channel="email",
            topic="sign_in",
            language=data["language"],
            recipient=data["email"],
            subject=subject,
            body="",
            state="written",
            created_at=clock.now(),
        )
        try:
            email.send(message.key, message.recipient, subject, body)
        except OSError as error:
            message.state, message.error = "failed", type(error).__name__
        session.add(message)

    return signin_link_requested
