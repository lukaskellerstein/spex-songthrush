"""Copies of teachers, courses and terms."""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.db.models import CourseCopy, TeacherCopy, TermCopy
from common.events import Event


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def teacher_changed(session: Session, event: Event) -> None:
    d = event.data
    session.merge(TeacherCopy(id=uuid.UUID(d["teacher_id"]), name=d["name"], active=d["active"]))


def course_changed(session: Session, event: Event) -> None:
    d = event.data
    session.merge(
        CourseCopy(
            id=uuid.UUID(d["course_id"]),
            kind=d["kind"],
            instrument=d["instrument"],
            minutes=d["minutes"],
            name_cs=d["name_cs"],
            name_en=d["name_en"],
        )
    )


def term_changed(session: Session, event: Event) -> None:
    d = event.data
    session.merge(
        TermCopy(
            id=uuid.UUID(d["term_id"]),
            school_year_id=uuid.UUID(d["school_year_id"]),
            year_label=d["year_label"],
            number=d["number"],
            first_day=date.fromisoformat(d["first_day"]),
            last_day=date.fromisoformat(d["last_day"]),
            confirm_by=_date(d["confirm_by"]),
        )
    )
