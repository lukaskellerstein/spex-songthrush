from typing import Any

from fastapi import FastAPI
from sqlalchemy.orm import Session

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.messages.email import Email, OutboxEmailSender

EMAIL_REQUESTED = "songthrush.email.requested"


def build(settings: Settings) -> FastAPI:
    sender = OutboxEmailSender(settings.outbox_dir)

    def send_email(db: Session, event_id: str, data: dict[str, Any]) -> None:
        sender.send(Email(data["to"], data["subject"], data["body"]), message_id=event_id)

    return create_app("messages", settings, subscriptions={EMAIL_REQUESTED: send_email})
