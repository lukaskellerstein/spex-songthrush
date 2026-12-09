import logging
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from st_common.config import base_url

from . import channels, sending, templates
from .models import Attending, Contact, Message

log = logging.getLogger("messages")


def family(db: Session, d: dict, _) -> None:
    contact = db.get(Contact, d["family_id"])
    if not contact:
        contact = Contact(family_id=d["family_id"], preferences={})
        db.add(contact)
    contact.name, contact.email, contact.phone = d["name"], d["email"], d["phone"]
    contact.language, contact.left = d["language"], d["left_on"] is not None


def family_deleted(db: Session, d: dict, _) -> None:
    for message in db.scalars(select(Message).where(Message.family_id == d["family_id"])):
        sender = channels.email_sender if message.channel == "email" else channels.sms_sender
        sender.forget(message.id)
    db.execute(delete(Message).where(Message.family_id == d["family_id"]))
    db.execute(delete(Attending).where(Attending.family_id == d["family_id"]))
    db.execute(delete(Contact).where(Contact.family_id == d["family_id"]))


def enrolment(db: Session, d: dict, _) -> None:
    item = db.get(Attending, d["enrolment_id"])
    if not item:
        item = Attending(enrolment_id=d["enrolment_id"])
        db.add(item)
    item.family_id, item.teacher_id = d["family_id"], d["teacher_id"]
    item.instrument = d["course"]["instrument"]
    item.group_course_id = d["course"]["group_course_id"]
    item.until = date.fromisoformat(d["end_date"] or d["term_end"])


def _to_family(db: Session, d: dict, event_id: str, kind: str, choice: str) -> None:
    contact = db.get(Contact, d["family_id"])
    if not contact:  # the family was deleted meanwhile
        log.warning("no contact for family %s; %s not sent", d["family_id"], kind)
        return
    subject, body, text = templates.render(kind, contact.language, d, base_url())
    if sending.wants(contact, choice):
        sending.email(db, event_id, contact.family_id, contact.email, kind, subject, body)
    # A lesson cancelled on the same day: also a text message.
    if kind in ("cancelled", "restored") and d["same_day"] and contact.phone and sending.wants(contact, "lesson_sms"):
        sending.sms(db, event_id, contact.family_id, contact.phone, kind, text)


def _family_message(kind: str, choice: str):
    def handler(db: Session, d: dict, event_id: str) -> None:
        _to_family(db, d, event_id, kind, choice)

    return handler


def signin_link(db: Session, d: dict, event_id: str) -> None:
    subject, body, _ = templates.render("signin", d["language"], d, base_url())
    sending.email(db, event_id, d["family_id"], d["email"], "signin", subject, body)


HANDLERS = {
    "school.family.upserted": family,
    "school.family.deleted": family_deleted,
    "school.enrolment.upserted": enrolment,
    "school.offer.created": _family_message("offer", "place_offers"),
    "school.trial.invited": _family_message("trial", "place_offers"),
    "school.continuation.opened": _family_message("continuation", "place_offers"),
    "school.lesson.cancelled": _family_message("cancelled", "lesson_email"),
    "school.lesson.moved": _family_message("moved", "lesson_email"),
    "school.lesson.restored": _family_message("restored", "lesson_email"),
    "school.makeup.booked": _family_message("makeup", "makeup_email"),
    "billing.invoice.issued": _family_message("invoice", "invoice"),
    "billing.reminder.due": _family_message("reminder", "reminder"),
    "billing.summer_course.booked": _family_message("summer_booked", "summer_course"),
    "billing.summer_course.booking_cancelled": _family_message("summer_cancelled", "summer_course"),
    "identity.signin_link.requested": signin_link,
}
