"""A break or an opening hour changes after the timetable exists (FR-017, R8).

Only future lessons change. Where an enrolment has been invoiced the lesson stays and is
cancelled by the school, with the usual rights; otherwise it is simply not held.
"""

import uuid
from datetime import date, time

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import cancellations, timetable
from app.db.models import Enrolment, Lesson, OpeningHours, Participant, Room
from app.domain import timetable as rules
from common import clock


def _future(session: Session):
    return select(Lesson).where(Lesson.state == "planned", Lesson.starts_at > clock.now())


def on_day(session: Session, day: date) -> list[Lesson]:
    return list(session.scalars(_future(session).where(Lesson.day == day).order_by(Lesson.start)))


def outside_hours(
    session: Session, building_id: uuid.UUID, weekday: int, window: tuple[time, time] | None
) -> list[Lesson]:
    """Future lessons in the building on that weekday that the new hours no longer cover."""
    query = _future(session).join(Room, Room.id == Lesson.room_id)
    lessons = session.scalars(query.where(Room.building_id == building_id).order_by(Lesson.day))
    windows = [window] if window else []
    return [
        x
        for x in lessons
        if x.day.weekday() == weekday and not rules.inside(x.start, x.minutes, windows)
    ]


def apply(session: Session, lessons: list[Lesson], who: str = "system") -> None:
    timetable.lock(session)
    invoiced: list[Lesson] = []
    affected: set[uuid.UUID] = set()
    removed: list[uuid.UUID] = []
    for lesson in lessons:
        enrolments = session.execute(
            select(Enrolment.id, Enrolment.invoiced)
            .join(Participant, Participant.enrolment_id == Enrolment.id)
            .where(Participant.lesson_id == lesson.id)
        ).all()
        affected.update(e.id for e in enrolments)
        if any(e.invoiced for e in enrolments):
            invoiced.append(lesson)
        else:
            removed.append(lesson.id)
    cancellations.cancel(session, invoiced, "school", who)
    session.execute(delete(Participant).where(Participant.lesson_id.in_(removed)))
    session.execute(delete(Lesson).where(Lesson.id.in_(removed)))
    session.flush()
    for ident in affected:
        enrolment = session.get(Enrolment, ident)
        assert enrolment
        timetable.publish_enrolment(session, enrolment)


def apply_opening_hours(
    session: Session, building_id: uuid.UUID, weekday: int, who: str = "system"
) -> None:
    row = session.scalar(
        select(OpeningHours).where(
            OpeningHours.building_id == building_id, OpeningHours.weekday == weekday
        )
    )
    window = (row.opens, row.closes) if row else None
    apply(session, outside_hours(session, building_id, weekday, window), who)
