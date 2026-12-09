"""Concerts and the lessons they displace."""

from collections.abc import Collection
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Concert, ConcertItem, Lesson, MakeupOffer, Room, SummerSession
from app.domain import concerts as rules
from app.domain.timetable import Booking
from common import clock


def teachers(session: Session, concert: Concert) -> set:
    query = select(ConcertItem.teacher_id).where(ConcertItem.concert_id == concert.id)
    return set(session.scalars(query))


def bookings(session: Session, days: Collection[date]) -> list[Booking]:
    found: list[Booking] = []
    query = select(Concert).where(Concert.state == "confirmed", Concert.day.in_(days))
    for concert in session.scalars(query):
        room = session.get(Room, concert.room_id)
        assert room
        found += rules.bookings(
            concert.day,
            concert.starts,
            concert.ends,
            room.id,
            room.building_id,
            teachers(session, concert),
        )
    return found


def _clashing(session: Session, concert: Concert, model, state: str) -> list:
    """Lessons or free make-up times in the hall, or with a program teacher, at that time."""
    start = rules.minutes(concert.starts.min, concert.starts)
    end = rules.minutes(concert.ends.min, concert.ends)
    query = select(model).where(
        model.day == concert.day,
        model.state == state,
        or_(model.room_id == concert.room_id, model.teacher_id.in_(teachers(session, concert))),
    )
    return [
        x
        for x in session.scalars(query.order_by(model.start))
        if (begins := x.start.hour * 60 + x.start.minute) < end and start < begins + x.minutes
    ]


def affected(session: Session, concert: Concert) -> list[Lesson]:
    found = _clashing(session, concert, Lesson, "planned")
    return [x for x in found if x.starts_at > clock.now()]


def offers(session: Session, concert: Concert) -> list[MakeupOffer]:
    return _clashing(session, concert, MakeupOffer, "free")


def summer_mornings(session: Session, concert: Concert) -> list[SummerSession]:
    """Mornings of a summer course in the hall, or with a program teacher, at that time. A
    paid course is not moved for a concert: the concert is."""
    start = concert.starts.hour * 60 + concert.starts.minute
    end = concert.ends.hour * 60 + concert.ends.minute
    query = select(SummerSession).where(
        SummerSession.day == concert.day,
        or_(
            SummerSession.room_id == concert.room_id,
            SummerSession.teacher_id.in_(teachers(session, concert)),
        ),
    )
    return [
        x
        for x in session.scalars(query)
        if (begins := x.start.hour * 60 + x.start.minute) < end and start < begins + x.minutes
    ]


def upcoming(session: Session) -> list[Concert]:
    query = select(Concert).where(Concert.state == "confirmed", Concert.day >= clock.today())
    return list(session.scalars(query))


def enforce(session: Session) -> None:
    """A weekly time may run over a concert evening: that one lesson is cancelled by the school,
    with the usual make-up and money rules."""
    from app.db import cancellations  # it imports the timetable, which calls this

    session.flush()
    for concert in upcoming(session):
        cancellations.cancel(session, affected(session, concert), "school")
