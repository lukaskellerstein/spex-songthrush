"""The rules of the summer course (specs/003-summer-course). Pure: the caller supplies the time."""

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from app.domain.timetable import age_on
from common import clock

DAYS = 5
DECIDED_BEFORE = timedelta(days=7)
HOLD = timedelta(minutes=15)
# Courses in these states take bookings and have mornings in the timetable.
ON_SALE = ("published", "going_ahead")


def days(first_day: date) -> list[date]:
    return [first_day + timedelta(days=n) for n in range(DAYS)]


def starts_at(first_day: date, start: time) -> datetime:
    return clock.prague_instant(first_day, start)


def decide_at(first_day: date, start: time) -> datetime:
    """A week before the first morning, at the course's starting time in Prague."""
    return clock.prague_instant(first_day - DECIDED_BEFORE, start)


def age_fits(birth_date: date, first_day: date, min_age: int, max_age: int) -> bool:
    return min_age <= age_on(birth_date, first_day) <= max_age


def places_taken(bookings: Iterable[tuple[str, datetime | None]], now: datetime) -> int:
    """From (state, hold_until): booked places, and places held while a parent pays."""
    return sum(
        1
        for state, hold_until in bookings
        if state == "booked" or (state == "held" and hold_until is not None and hold_until > now)
    )


def booking_open(state: str, first_day: date, start: time, now: datetime) -> bool:
    return state in ON_SALE and now < starts_at(first_day, start)


def can_give_up(booking_state: str, first_day: date, start: time, now: datetime) -> bool:
    return booking_state == "booked" and now < decide_at(first_day, start)


def enough(children: int, minimum: int) -> bool:
    return children >= minimum
