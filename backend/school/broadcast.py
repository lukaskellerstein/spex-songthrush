"""The office writes one email to a group of parents."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from common import clock
from common.auth import require
from common.service import get_session
from common.web import fail
from school import notify, summer
from school.models import Family, Place, Slot, Student, Term

router = APIRouter()
office = require("director", "office")


class Broadcast(BaseModel):
    scope: Literal["teacher", "course", "all"]
    id: str | None = None
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)


def recipients(session: Session, scope: str, id_: str | None) -> list[str]:
    """Family ids, each once. A teacher's or course's students are those with a place now
    or later."""
    if scope == "all":
        query = select(Family.id).where(Family.left_on.is_(None))
        return sorted(set(session.scalars(query)) - summer.only_summer(session))
    if not id_:
        raise fail("missing_target")
    column = Slot.teacher_id if scope == "teacher" else Slot.course_id
    families = (
        select(Student.family_id)
        .join(Place, Place.student_id == Student.id)
        .join(Slot, Slot.id == Place.slot_id)
        .join(Term, Term.id == Slot.term_id)
        .where(column == id_, Place.status == "active", Term.end >= clock.today())
        .distinct()
    )
    return sorted(session.scalars(families))


@router.post("/broadcast")
def send(body: Broadcast, session: Session = Depends(get_session),
         _: object = Depends(office)) -> dict[str, int]:
    families = recipients(session, body.scope, body.id)
    if not families:
        raise fail("no_recipients")
    for family_id in families:
        notify.family(
            session, family_id, "broadcast", {"subject": body.subject, "body": body.body}
        )
    session.commit()
    return {"families": len(families)}
