"""This service's API, served behind /api/messages (AD-2). Every endpoint declares its access."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure
from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep, advisory_xact_lock
from songthrush_common.errors import ApiError

from . import choices, delivery, rules
from .models import BulkEmail, Contact, Enrolment, Message, Teacher

router = APIRouter()

Office = Depends(require("office"))
Parent = Depends(require("parent"))

PAGE = 50
_NO_NUL = r"^[^\x00]*$"  # PostgreSQL cannot store one
Subject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=_NO_NUL)
]
Body = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000, pattern=_NO_NUL)
]
OptionalSubject = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200, pattern=_NO_NUL)
]
OptionalBody = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=10000, pattern=_NO_NUL)
]


class Target(BaseModel):
    to: Literal["school", "teacher", "course", "instrument"]
    target_id: uuid.UUID | None = None
    instrument: Annotated[str, StringConstraints(max_length=50, pattern=_NO_NUL)] | None = None


class Bulk(Target):
    id: uuid.UUID
    subject_cs: Subject
    body_cs: Body
    subject_en: OptionalSubject | None = None
    body_en: OptionalBody | None = None


# --- bulk email ---------------------------------------------------------------------------


def _current(session: Session) -> tuple[list[Enrolment], dict[uuid.UUID, Contact]]:
    """Enrolments that make a family one of "the parents of", and the families' contacts."""
    today = clock.today()
    rows = session.scalars(
        select(Enrolment).where(Enrolment.status == "active", Enrolment.term_end >= today)
    ).all()
    contacts = {
        c.family_id: c
        for c in session.scalars(
            select(Contact).where(Contact.family_id.in_({row.family_id for row in rows}))
        )
    }
    statuses = {family_id: contact.status for family_id, contact in contacts.items()}
    return rules.current_enrolments(rows, statuses, today), contacts


def _recipients(session: Session, target: Target) -> tuple[list[Contact], int]:
    """Who gets it, and how many of those aimed at switched announcements off."""
    current, contacts = _current(session)
    aimed = rules.targeted(current, target.to, target.target_id, target.instrument)
    off = choices.families_without(session, "email", "announcement")
    wanting = [contacts[family_id] for family_id in aimed if family_id not in off]
    return wanting, len(aimed) - len(wanting)


@router.get("/bulk/targets", dependencies=[Office])
def targets(session: SessionDep):
    """The teachers, courses and instruments that have current students."""
    current, _ = _current(session)
    teachers = session.scalars(
        select(Teacher).where(Teacher.id.in_({e.teacher_id for e in current}))
    )
    courses = {e.course_id: e.course_name_cs for e in current}

    def listed(pairs):
        ordered = sorted(pairs, key=lambda pair: (pair[1].casefold(), str(pair[0])))
        return [{"id": key, "name": name} for key, name in ordered]

    return {
        "teachers": listed((t.id, t.name) for t in teachers),
        "courses": listed(courses.items()),
        # Codes; the screen has the words.
        "instruments": sorted({e.instrument for e in current if e.instrument}),
    }


@router.post("/bulk/preview", dependencies=[Office])
def preview(body: Target, session: SessionDep):
    wanting, opted_out = _recipients(session, body)
    return {
        "recipients": len(wanting),
        "english": sum(contact.language == "en" for contact in wanting),
        "opted_out": opted_out,
    }


@router.post("/bulk")
def send_bulk(body: Bulk, request: Request, session: SessionDep, principal: Principal = Office):
    """Queue one email per recipient family. The same `id` again changes nothing."""
    advisory_xact_lock(session, f"messages:bulk:{body.id}")
    earlier = session.get(BulkEmail, body.id)
    if earlier is not None:
        return {"recipients": earlier.recipients}
    wanting, _ = _recipients(session, body)
    # Not one being erased meanwhile (locks in id order).
    wanting = [
        contact
        for contact in sorted(wanting, key=lambda c: str(c.family_id))
        if not erasure.erased(session, contact.family_id)
    ]
    if not wanting:
        raise ApiError(409, "no_recipients", "Nobody would get this email")
    english = bool(body.subject_en and body.body_en)
    if not english and any(contact.language == "en" for contact in wanting):
        raise ApiError(422, "english_text_missing", "Some recipients read English")
    now = clock.now()
    session.add(
        BulkEmail(
            id=body.id,
            target=body.to,
            target_id=body.target_id if body.to in ("teacher", "course") else None,
            instrument=body.instrument if body.to == "instrument" else None,
            subject_cs=body.subject_cs,
            body_cs=body.body_cs,
            subject_en=body.subject_en or None,
            body_en=body.body_en or None,
            sent_by=principal.id,
            sent_at=now,
            recipients=len(wanting),
        )
    )
    url = f"{request.app.state.settings.public_url.rstrip('/')}/family/messages"
    for contact in wanting:
        in_english = contact.language == "en"
        subject = body.subject_en if in_english else body.subject_cs
        text = body.body_en if in_english else body.body_cs
        delivery.queue(
            session,
            source_id=body.id,
            channel="email",
            kind="announcement",
            family_id=contact.family_id,
            to_name=contact.name,
            to_address=contact.email,
            subject=" ".join(subject.split()),
            body=rules.bulk_email(contact.language, text, url),
            created_at=now,
        )
    return {"recipients": len(wanting)}


# --- the sent log -------------------------------------------------------------------------


def _log_row(message: Message) -> dict:
    return {
        "id": message.id,
        "channel": message.channel,
        "kind": message.kind,
        "name": message.to_name,
        "address": message.to_address,
        "subject": message.subject,
        # A sign-in link holds its token: never in an answer.
        "body": None if message.kind == rules.SIGNIN_LINK else message.body,
        "status": message.status,
        "queued_at": message.created_at,
        "sent_at": message.sent_at,
    }


@router.get("/log", dependencies=[Office])
def sent_log(
    session: SessionDep,
    q: Annotated[str, Query(max_length=200, pattern=_NO_NUL)] = "",
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
):
    """Newest first, a page at a time; `q` searches names, addresses and texts."""
    query = select(Message).order_by(Message.created_at.desc(), Message.id.desc())
    if wanted := q.strip():
        escaped = wanted.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        family = select(Contact.family_id).where(Contact.family_name.ilike(pattern))
        query = query.where(
            or_(
                Message.to_name.ilike(pattern),
                Message.to_address.ilike(pattern),
                Message.subject.ilike(pattern),
                Message.family_id.in_(family),
                # A link's token cannot be searched for either.
                and_(Message.kind != rules.SIGNIN_LINK, Message.body.ilike(pattern)),
            )
        )
    found = session.scalars(query.offset(offset).limit(PAGE + 1)).all()
    return {"items": [_log_row(m) for m in found[:PAGE]], "more": len(found) > PAGE}


# --- parents' choices ---------------------------------------------------------------------


class EmailChoices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    place_offer: StrictBool
    lesson_cancellation: StrictBool
    makeup_booking: StrictBool
    announcement: StrictBool
    trial_invitation: StrictBool
    lesson_moved: StrictBool


class SmsChoices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesson_cancellation: StrictBool


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailChoices
    sms: SmsChoices


def _family(principal: Principal) -> uuid.UUID:
    if principal.family_id is None:
        raise ApiError(404, "family_not_found", "This account has no family")
    return principal.family_id


@router.get("/family/preferences")
def preferences(session: SessionDep, principal: Principal = Parent):
    return rules.choices(choices.switched_off(session, _family(principal)))


@router.put("/family/preferences")
def set_preferences(body: Choices, session: SessionDep, principal: Principal = Parent):
    family_id = _family(principal)
    if erasure.erased(session, family_id):
        raise ApiError(404, "family_not_found", "This account has no family")
    off = rules.switched_off_in(body.model_dump())
    choices.replace(session, family_id, off)
    return rules.choices(off)
