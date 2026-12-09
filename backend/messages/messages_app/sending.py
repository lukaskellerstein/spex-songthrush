import uuid

from sqlalchemy.orm import Session

from . import channels
from .models import Contact, Message

# What a parent can switch off. Sign-in links, invoices, reminders and summer course
# bookings always go.
CHOICES = ["place_offers", "lesson_email", "lesson_sms", "makeup_email", "announcements"]
ALWAYS = {"signin", "invoice", "reminder", "summer_course"}


def wants(contact: Contact, choice: str) -> bool:
    return choice in ALWAYS or contact.preferences.get(choice, True)


def message_id(source: str, recipient: str, channel: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source}/{recipient}/{channel}"))


def email(db: Session, source: str, family_id: str | None, to: str, category: str, subject: str,
          body: str) -> None:
    subject = " ".join(subject.split())[:300]
    id = message_id(source, to, "email")
    if db.get(Message, id):
        return
    db.add(Message(id=id, family_id=family_id, channel="email", category=category, recipient=to,
                   subject=subject, body=body))
    db.flush()
    channels.email_sender.send(id, to, subject, body)


def sms(db: Session, source: str, family_id: str, to: str, category: str, text: str) -> None:
    id = message_id(source, to, "sms")
    if db.get(Message, id):
        return
    db.add(Message(id=id, family_id=family_id, channel="sms", category=category, recipient=to, body=text))
    db.flush()
    channels.sms_sender.send(id, to, text)
