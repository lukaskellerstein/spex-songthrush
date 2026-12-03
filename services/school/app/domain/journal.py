"""Closed months and erased families, kept outside the database (R11).

A closed month is written with its lessons and marks, ids and times only: no names and no
notes. After a restore the month is put back exactly, and erased families are erased again."""

import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.models import (
    Course,
    Enrolment,
    Family,
    Group,
    Lesson,
    MonthLock,
    Participant,
    Room,
    Student,
    Teacher,
    Term,
)
from common import journal

# Set when the service starts; the folder lives beside the backups.
DIRECTORY: str | None = None


def _days(month: str) -> tuple[date, date]:
    first = date.fromisoformat(f"{month}-01")
    return first, (first + timedelta(days=32)).replace(day=1)


def _in_month(month: str):
    first, following = _days(month)
    return select(Lesson).where(Lesson.day >= first, Lesson.day < following)


def month(session: Session, lock: MonthLock) -> None:
    if not DIRECTORY:
        return
    session.flush()
    lessons = list(session.scalars(_in_month(lock.month)))
    participants = session.scalars(
        select(Participant).where(Participant.lesson_id.in_([x.id for x in lessons]))
    )
    record = {
        "lock": journal.row(lock),
        "lessons": [journal.row(x) for x in lessons],
        "participants": [journal.row(x) | {"note": ""} for x in participants],
    }
    journal.write(DIRECTORY, "month", lock.month, record)


def erased(family_id: uuid.UUID) -> None:
    if DIRECTORY:
        journal.write(DIRECTORY, "erased", family_id, {"family_id": family_id})


def erased_families() -> list[uuid.UUID]:
    if not DIRECTORY or not Path(DIRECTORY).is_dir():
        return []
    return [uuid.UUID(x["family_id"]) for x in journal.read(DIRECTORY, "erased")]


def _exists(session: Session, model: type, ident: Any) -> bool:
    return ident is not None and session.get(model, ident) is not None


def _put_back_lessons(session: Session, record: dict[str, Any]) -> None:
    wanted = {x["id"]: x for x in (journal.values(Lesson, r) for r in record["lessons"])}
    here = list(session.scalars(_in_month(record["lock"]["month"])))
    gone = [x.id for x in here if x.id not in wanted]
    if gone:
        session.execute(update(Lesson).where(Lesson.moved_to_id.in_(gone)).values(moved_to_id=None))
        session.execute(delete(Lesson).where(Lesson.id.in_(gone)))
    # Free the times first, so that no lesson clashes with another's old place.
    kept = [x.id for x in here if x.id in wanted]
    session.execute(delete(Participant).where(Participant.lesson_id.in_(kept)))
    session.execute(update(Lesson).where(Lesson.id.in_(kept)).values(state="moved"))
    session.flush()
    restored = set()
    for stored in wanted.values():
        # Something created after the backup that the month's lesson cannot do without.
        needed = ((Term, "term_id"), (Course, "course_id"), (Teacher, "teacher_id"))
        if not all(_exists(session, m, stored[k]) for m, k in (*needed, (Room, "room_id"))):
            continue
        for model, key in ((Enrolment, "enrolment_id"), (Group, "group_id")):
            if not _exists(session, model, stored[key]):
                stored[key] = None
        session.merge(Lesson(**(stored | {"moved_to_id": None})))
        restored.add(stored["id"])
    session.flush()
    for stored in wanted.values():
        target = stored["moved_to_id"]
        if stored["id"] in restored and _exists(session, Lesson, target):
            session.execute(
                update(Lesson).where(Lesson.id == stored["id"]).values(moved_to_id=target)
            )
    for item in record["participants"]:
        stored = journal.values(Participant, item)
        if stored["lesson_id"] in restored and _exists(session, Student, stored["student_id"]):
            if not _exists(session, Enrolment, stored["enrolment_id"]):
                stored["enrolment_id"] = None
            session.add(Participant(**stored))
    session.flush()


def apply_months(session: Session) -> int:
    """Puts back each closed month the backup does not have as closed."""
    if not DIRECTORY or not Path(DIRECTORY).is_dir():
        return 0
    added = 0
    for record in journal.read(DIRECTORY, "month"):
        if session.get(MonthLock, record["lock"]["month"]):
            continue
        _put_back_lessons(session, record)
        session.add(MonthLock(**journal.values(MonthLock, record["lock"])))
        session.flush()
        added += 1
    return added


def families_to_erase(session: Session) -> list[Family]:
    found = (session.get(Family, ident) for ident in erased_families())
    return [f for f in found if f and f.erased_at is None]
