import base64
from typing import Any

from sqlalchemy.orm import Session

from common import clock
from common.events import Handler
from messages.family import family_saved
from messages.models import Message
from messages.notify import notify
from messages.personal import family_deleted
from messages.templates import render
from messages.transport import Attachment, Email, EmailSender, TextSender


class Messenger:
    def __init__(self, email: EmailSender, text: TextSender) -> None:
        self.email = email
        self.text = text

    def send_email(
        self,
        session: Session,
        message_id: str,
        to: str,
        kind: str,
        subject: str,
        body: str,
        family_id: str | None = None,
        attachments: list[Attachment] | None = None,
    ) -> None:
        if session.get(Message, message_id):
            return
        self.email.send(Email(message_id, to, subject, body, attachments or []))
        self._record(session, message_id, "email", to, kind, subject, body, family_id)

    def send_text(
        self,
        session: Session,
        message_id: str,
        phone: str,
        kind: str,
        body: str,
        family_id: str | None = None,
    ) -> None:
        if session.get(Message, message_id):
            return
        self.text.send(message_id, phone, body)
        self._record(session, message_id, "sms", phone, kind, "", body, family_id)

    def _record(
        self,
        session: Session,
        message_id: str,
        channel: str,
        recipient: str,
        kind: str,
        subject: str,
        body: str,
        family_id: str | None,
    ) -> None:
        session.add(
            Message(
                id=message_id,
                channel=channel,
                recipient=recipient,
                family_id=family_id,
                kind=kind,
                subject=subject,
                body=body,
                created_at=clock.now(),
            )
        )
        session.flush()


def attachments_of(payload: dict[str, Any]) -> list[Attachment]:
    return [
        Attachment(a["name"], base64.b64decode(a["content"]))
        for a in payload.get("attachments", [])
    ]


def handlers(messenger: Messenger, public_url: str) -> dict[str, Handler]:
    def notify_family(session: Session, p: dict[str, Any]) -> None:
        notify(messenger, public_url, session, p)

    def deleted(session: Session, p: dict[str, Any]) -> None:
        family_deleted(messenger, session, p)

    def email_requested(session: Session, p: dict[str, Any]) -> None:
        """One email to one address: {to, language, template, params}."""
        params = {"url": public_url, **p["params"]}
        subject, body = render(p["template"], p["language"], params)
        messenger.send_email(
            session,
            p["_event_id"],
            p["to"],
            p["template"],
            subject,
            body,
            p.get("family_id"),
            attachments_of(p),
        )

    def sms_requested(session: Session, p: dict[str, Any]) -> None:
        """One text message to one number: {phone, language, template, params}."""
        _, body = render(p["template"], p["language"], p["params"])
        messenger.send_text(
            session, p["_event_id"], p["phone"], p["template"], body, p.get("family_id")
        )

    return {
        "email.requested": email_requested,
        "sms.requested": sms_requested,
        "family.saved": family_saved,
        "notify": notify_family,
        "family.deleted": deleted,
    }
