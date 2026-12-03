from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.auth import User, office_only, parent_only
from st_common.db import get_db, new_id
from st_common.errors import AppError, not_found

from . import sending
from .models import Announcement, Attending, Contact, Message

router = APIRouter()
DB = Depends(get_db, scope="function")


class Preferences(BaseModel):
    place_offers: bool
    lesson_email: bool
    lesson_sms: bool
    makeup_email: bool
    announcements: bool


class Audience(BaseModel):
    type: str = Field(pattern="^(school|teacher|instrument|group)$")
    id: str | None = None  # a teacher, an instrument or a group course


class NewAnnouncement(BaseModel):
    audience: Audience
    subject_cs: str = Field(min_length=1, max_length=200)
    body_cs: str = Field(min_length=1, max_length=5000)
    subject_en: str = Field("", max_length=200)
    body_en: str = Field("", max_length=5000)


def contact_of(db: Session, user: User) -> Contact:
    contact = db.get(Contact, user.family_id)
    if not contact:
        raise not_found("family")
    return contact


@router.get("/preferences")
def preferences(user: User = Depends(parent_only), db: Session = DB) -> dict:
    contact = contact_of(db, user)
    return {choice: sending.wants(contact, choice) for choice in sending.CHOICES}


@router.put("/preferences")
def set_preferences(body: Preferences, user: User = Depends(parent_only), db: Session = DB) -> dict:
    contact_of(db, user).preferences = body.model_dump()
    return {}


def recipients(db: Session, audience: Audience) -> list[Contact]:
    """The parents of one teacher's students, of one course, or of the whole school, who
    have not switched announcements off."""
    query = select(Attending.family_id).where(Attending.until >= clock.today())
    if audience.type != "school":
        if not audience.id:
            raise AppError("choose_audience", 422)
        column = {"teacher": Attending.teacher_id, "instrument": Attending.instrument,
                  "group": Attending.group_course_id}[audience.type]
        query = query.where(column == audience.id)
    rows = db.scalars(select(Contact).where(Contact.family_id.in_(query), Contact.left.is_(False))
                      .order_by(Contact.email))
    return [c for c in rows if sending.wants(c, "announcements")]


@router.post("/office/announcements/count")
def count(body: Audience, user: User = Depends(office_only), db: Session = DB) -> dict:
    return {"families": len(recipients(db, body))}


@router.post("/office/announcements")
def announce(body: NewAnnouncement, user: User = Depends(office_only), db: Session = DB) -> dict:
    found = recipients(db, body.audience)
    if not found:
        raise AppError("no_recipients")
    id = new_id()
    for contact in found:
        english = contact.language == "en" and body.subject_en and body.body_en
        sending.email(db, id, contact.family_id, contact.email, "announcement",
                      body.subject_en if english else body.subject_cs,
                      body.body_en if english else body.body_cs)
    db.add(Announcement(id=id, audience=body.audience.model_dump(), subject_cs=body.subject_cs,
                        body_cs=body.body_cs, subject_en=body.subject_en, body_en=body.body_en,
                        sent_by=user.name, sent_to=len(found)))
    return {"sent": len(found)}


@router.get("/office/announcements")
def announcements(user: User = Depends(office_only), db: Session = DB) -> list:
    rows = db.scalars(select(Announcement).order_by(Announcement.created_at.desc()).limit(100))
    return [{"id": a.id, "audience": a.audience, "subject": a.subject_cs, "body": a.body_cs,
             "sent_by": a.sent_by, "sent_to": a.sent_to, "at": a.created_at.isoformat()} for a in rows]


def message_view(m: Message) -> dict:
    return {"id": m.id, "channel": m.channel, "category": m.category, "to": m.recipient, "subject": m.subject,
            "body": m.body, "at": m.created_at.isoformat()}


@router.get("/office/messages")
def log(family_id: str | None = None, user: User = Depends(office_only), db: Session = DB) -> list:
    query = select(Message).where(Message.category != "signin").order_by(Message.created_at.desc()).limit(200)
    if family_id:
        query = query.where(Message.family_id == family_id)
    return [message_view(m) for m in db.scalars(query)]


@router.get("/export/me")
def export_me(user: User = Depends(parent_only), db: Session = DB) -> dict:
    contact = db.get(Contact, user.family_id)
    rows = db.scalars(select(Message).where(Message.family_id == user.family_id).order_by(Message.created_at))
    return {
        "contact": contact and {"name": contact.name, "email": contact.email, "phone": contact.phone,
                                "language": contact.language},
        "choices": contact and {c: sending.wants(contact, c) for c in sending.CHOICES},
        # A sign-in link is a key to the account, not part of a download.
        "messages": [message_view(m) | ({"body": ""} if m.category == "signin" else {}) for m in rows],
    }
