"""Turn a request for a message into an email or a text message, and log it."""

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush.common import clock
from songthrush.common.config import Settings
from songthrush.messages import templates
from songthrush.messages.email import Email, OutboxEmailSender
from songthrush.messages.models import Contact, SentMessage, Stopped, TurnedOff
from songthrush.messages.sms import OutboxTextSender, TextMessage


def on_family_saved(db: Session, event_id: str, data: dict[str, Any]) -> None:
    db.merge(Contact(**data))


def on_family_access(db: Session, event_id: str, data: dict[str, Any]) -> None:
    row = db.get(Stopped, data["account_id"])
    if data["stopped"] and row is None:
        db.add(Stopped(account_id=data["account_id"]))
    elif not data["stopped"] and row is not None:
        db.delete(row)


class Messenger:
    def __init__(self, settings: Settings) -> None:
        self.public_url = settings.public_url
        self.email = OutboxEmailSender(settings.outbox_dir)
        self.text = OutboxTextSender(settings.outbox_dir)

    def on_family_deleted(self, db: Session, event_id: str, data: dict[str, Any]) -> None:
        """Forget the family, with the messages written for it into the outbox."""
        account_id = data["account_id"]
        sent = select(SentMessage.id).where(SentMessage.account_id == account_id)
        for message_id in db.scalars(sent):
            (self.email.folder / f"{message_id}.eml").unlink(missing_ok=True)
            (self.text.folder / f"{message_id}.txt").unlink(missing_ok=True)
        for model in (SentMessage, Contact, TurnedOff, Stopped):
            db.execute(delete(model).where(model.account_id == account_id))

    def on_requested(self, db: Session, event_id: str, request: dict[str, Any]) -> None:
        """{kind, account_id, data} and, where school may not know the account, to, name
        and language."""
        name_of_kind, account_id = request["kind"], request["account_id"]
        kind = templates.KINDS[name_of_kind]
        turned_off = db.get(TurnedOff, (account_id, name_of_kind))
        if db.get(Stopped, account_id) or (turned_off and not kind.always):
            return
        contact = db.get(Contact, account_id)
        if contact is None and "to" not in request:
            # School's news of the family is still on its way: the bus tries again.
            raise LookupError(f"no contact for account {account_id}")
        language = contact.language if contact else request["language"]
        if kind.channel == "sms":
            to = contact.phone if contact else ""
            if not to:
                return
        else:
            to = request.get("to") or (contact.email if contact else "")
        values = dict(request.get("data", {}))
        values["name"] = request.get("name") or (contact.name if contact else "")
        if "token" in values:
            # The token is after "#", so web servers never see or log it.
            values["link"] = f"{self.public_url}/signin?lang={language}#token={values['token']}"
        subject, body = templates.render(name_of_kind, language, values)
        if kind.channel == "sms":
            self.text.send(TextMessage(to, body), message_id=event_id)
        else:
            self.email.send(Email(to, subject, body), message_id=event_id)
        db.add(
            SentMessage(
                id=event_id,
                kind=name_of_kind,
                channel=kind.channel,
                account_id=account_id,
                to=to,
                language=language,
                subject=subject,
                sent_at=clock.now(),
            )
        )
