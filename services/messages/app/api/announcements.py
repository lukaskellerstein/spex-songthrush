"""One email to the parents of a teacher's students, of a course or of the school (FR-040)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Announcement, ContactCopy
from app.domain import families, preferences
from common import clock
from common.api import Name, Text, Tx
from common.auth import Identity, require

router = APIRouter()
office = require("office")


class AnnouncementIn(BaseModel):
    audience: Literal["teacher", "course", "school"]
    audience_id: uuid.UUID | None = None
    subject_cs: Name
    body_cs: Text
    subject_en: Name
    body_en: Text

    @model_validator(mode="after")
    def complete(self) -> "AnnouncementIn":
        if not (self.body_cs.strip() and self.body_en.strip()):
            raise ValueError("the text is required in both languages")
        if (self.audience == "school") != (self.audience_id is None):
            raise ValueError("say which teacher or course, and nothing for the school")
        return self


def _audience(request: Request, session: Session, body: AnnouncementIn) -> list[ContactCopy]:
    # Asked of the school, which knows who studies what.
    answer = request.app.state.bus.request(
        "school",
        "audience",
        {"audience": body.audience, "id": str(body.audience_id) if body.audience_id else None},
    )
    ids = {uuid.UUID(i) for i in answer["family_ids"]}
    return list(session.scalars(select(ContactCopy).where(ContactCopy.family_id.in_(ids))))


def _skipped(session: Session, found: list[ContactCopy]) -> int:
    return sum(
        not preferences.wanted("announcement", families.choices(session, f.family_id))
        for f in found
    )


@router.post("/announcements/preview", dependencies=[Depends(office)])
def preview(body: AnnouncementIn, request: Request, session: Tx) -> dict[str, int]:
    found = _audience(request, session, body)
    return {"families": len(found), "skipped": _skipped(session, found)}


@router.post("/announcements", status_code=201)
def send(
    body: AnnouncementIn, request: Request, session: Tx, identity: Identity = Depends(office)
) -> dict[str, object]:
    found = _audience(request, session, body)
    announcement = Announcement(
        author=identity.account_id,
        audience=body.audience,
        audience_id=body.audience_id,
        subject_cs=body.subject_cs,
        body_cs=body.body_cs,
        subject_en=body.subject_en,
        body_en=body.body_en,
        family_ids=[str(f.family_id) for f in found],
        created_at=clock.now(),
    )
    session.add(announcement)
    session.flush()
    for family in found:
        english = family.language == "en"
        subject = body.subject_en if english else body.subject_cs
        text = body.body_en if english else body.body_cs
        # One email per family: all its addresses on the one message.
        recipients = ", ".join(c["email"] for c in family.contacts)
        families.email_once(
            session,
            family,
            "announcement",
            f"announcement-{announcement.id}-{family.family_id}",
            recipients,
            subject,
            text,
        )
    return {"id": announcement.id, "families": len(found)}
