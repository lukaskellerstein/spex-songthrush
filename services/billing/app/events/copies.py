"""Families, children and enrolments as the school last said."""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.db.models import EnrolmentCopy, FamilyCopy, StudentCopy
from common.events import Event


def family_changed(session: Session, event: Event) -> None:
    d = event.data
    family_id = uuid.UUID(d["family_id"])
    session.merge(
        FamilyCopy(
            id=family_id,
            language=d["language"],
            contacts=d["contacts"],
            left_on=date.fromisoformat(d["left_on"]) if d.get("left_on") else None,
        )
    )
    for student in d["students"]:
        session.merge(
            StudentCopy(
                id=uuid.UUID(student["id"]),
                family_id=family_id,
                name=student["name"],
                birth_date=date.fromisoformat(student["birth_date"]),
            )
        )


def enrolment_changed(session: Session, event: Event) -> None:
    d = event.data
    ident = uuid.UUID(d["enrolment_id"])
    found = session.get(EnrolmentCopy, ident)
    if found is None:
        found = EnrolmentCopy(id=ident, n=d["n"], k=d["k"], discounted=False)
        session.add(found)
    found.student_id = uuid.UUID(d["student_id"])
    found.family_id = uuid.UUID(d["family_id"])
    found.course_id = uuid.UUID(d["course_id"])
    found.term_id = uuid.UUID(d["term_id"])
    found.state = d["state"]
    found.any_lesson_taken = d["any_lesson_taken"]
    # Leaving does not shorten what a started term costs (FR-016).
    if d["state"] != "ended":
        found.n, found.k = d["n"], d["k"]
