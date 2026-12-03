"""Events messages listens to."""

from datetime import datetime

from sqlalchemy.orm import Session

from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from . import rules
from .email import Email, EmailSender


def subscriptions(sender: EmailSender) -> list[Subscription]:
    def signin_link_requested(session: Session, envelope: Envelope) -> None:
        # Sign-in links always go (PRD A21): no preference is consulted.
        data = envelope.data
        subject, body = rules.signin_link_email(
            data["language"], data["name"], data["url"], datetime.fromisoformat(data["expires_at"])
        )
        # The id comes from the event, so a redelivery rewrites the same file.
        sender.send(
            Email(
                id=envelope.id,
                created_at=envelope.occurred_at,
                to_address=data["email"],
                to_name=data["name"],
                subject=subject,
                body=body,
            )
        )

    return [Subscription("identity.signin_link_requested", signin_link_requested)]
