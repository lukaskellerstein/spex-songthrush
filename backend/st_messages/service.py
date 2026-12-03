from sqlalchemy import select

from st_common import clock
from st_common.db import Database

from . import gateways
from .models import Contact, Enrolment, Message, Preference, Term
from .templates import render

# What parents may switch off. Invoices, reminders and sign-in links always go.
CHOICES = ("place_offered", "lesson_cancelled", "sms_cancelled", "makeup_booked", "school_news")


def preferences(s, family_id: str) -> dict[str, bool]:
    s.flush()
    stored = {p.category: p.enabled for p in s.scalars(select(Preference).where(Preference.family_id == family_id))}
    return {c: stored.get(c, True) for c in CHOICES}


def set_preferences(s, family_id: str, values: dict[str, bool]) -> None:
    for category, enabled in values.items():
        if category not in CHOICES:
            continue
        row = s.get(Preference, (family_id, category))
        if row is None:
            s.add(Preference(family_id=family_id, category=category, enabled=enabled))
        else:
            row.enabled = enabled
    s.flush()


def queue(s, category: str, family_id: str | None, channel: str, to: str, subject: str, body: str) -> None:
    s.add(Message(at=clock.now(), family_id=family_id, channel=channel, category=category, to=to, subject=subject,
                  body=body))


# Messages about keeping a place follow the same choice as the offer of one.
SAME_CHOICE = {"reenrolment": "place_offered", "lapsed": "place_offered"}


def notify(s, category: str, family_id: str, values: dict, to: str | None = None, language: str | None = None):
    contact = s.get(Contact, family_id)
    to = to or (contact.email if contact else None)
    choice = SAME_CHOICE.get(category, category)
    if to is None or (choice in CHOICES and not preferences(s, family_id)[choice]):
        return
    subject, body = render(category, language or contact.language, values)
    queue(s, category, family_id, "email", to, subject, body)


def text(s, family_id: str, values: dict) -> None:
    contact = s.get(Contact, family_id)
    if contact and contact.phone and preferences(s, family_id)["sms_cancelled"]:
        _, body = render("sms_cancelled", contact.language, values)
        queue(s, "sms_cancelled", family_id, "sms", contact.phone, "", body)


def audience(s, kind: str, id: str | None) -> list[str]:
    """Families with a current place (in a term that has not ended)."""
    s.flush()
    query = (select(Enrolment.family_id).join(Term, Term.id == Enrolment.term_id)
             .where(Enrolment.status.in_(("active", "awaiting")), Term.ends >= clock.today()).distinct())
    if kind == "teacher":
        query = query.where(Enrolment.teacher_id == id)
    elif kind == "course":
        query = query.where(Enrolment.course_id == id)
    return list(s.scalars(query))


def bulk(s, kind: str, id: str | None, texts: dict) -> int:
    count = 0
    for family_id in audience(s, kind, id):
        contact = s.get(Contact, family_id)
        if contact and preferences(s, family_id)["school_news"]:
            lang = contact.language
            queue(s, "school_news", family_id, "email", contact.email, texts[f"subject_{lang}"],
                  texts[f"body_{lang}"])
            count += 1
    return count


def deliver(db: Database, limit: int = 200) -> None:
    """Hand queued messages to the gateways, one transaction each."""
    for _ in range(limit):
        with db.session() as s:
            m = s.scalar(select(Message).where(Message.sent_at.is_(None)).order_by(Message.at).limit(1)
                         .with_for_update(skip_locked=True))
            if m is None:
                return
            if m.channel == "email":
                gateways.email.send(m.id, m.to, m.subject, m.body)
            else:
                gateways.sms.send(m.id, m.to, m.body)
            m.sent_at = clock.now()
            if m.category == "signin":
                m.body = ""  # whoever reads the log must not be able to sign in
