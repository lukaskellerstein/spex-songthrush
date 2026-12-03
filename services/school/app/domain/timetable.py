"""The rules a lesson must obey (FR-018). Pure: the caller supplies what already exists."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time

TRAVEL_MINUTES = 30


@dataclass(frozen=True)
class Booking:
    day: date
    start: time
    minutes: int
    teacher: object
    room: object
    building: object
    students: frozenset
    label: str = ""


@dataclass(frozen=True)
class Room:
    capacity: int
    has_piano: bool
    has_grand: bool
    is_drum_room: bool


@dataclass(frozen=True)
class Violation:
    rule: str
    clash: str | None = None


def minute(of_day: time) -> int:
    return of_day.hour * 60 + of_day.minute


def clash(new: Booking, existing: Iterable[Booking]) -> Violation | None:
    """Two places at once, or too little time to get to the other building."""
    start, end = minute(new.start), minute(new.start) + new.minutes
    for other in existing:
        if other.day != new.day:
            continue
        other_start = minute(other.start)
        # Minutes between the two; negative when they overlap.
        gap = max(other_start - end, start - (other_start + other.minutes))
        if gap < 0:
            if other.teacher == new.teacher:
                return Violation("teacher_busy", other.label)
            if other.room == new.room:
                return Violation("room_busy", other.label)
            if other.students & new.students:
                return Violation("student_busy", other.label)
        elif (
            gap < TRAVEL_MINUTES and other.teacher == new.teacher and other.building != new.building
        ):
            return Violation("travel_time", other.label)
    return None


def room_rule(instrument: str | None, room: Room, size: int) -> Violation | None:
    if instrument == "drums" and not room.is_drum_room:
        return Violation("needs_drum_room")
    if instrument == "piano" and not (room.has_piano or room.has_grand):
        return Violation("needs_piano")
    if size > room.capacity:
        return Violation("room_too_small")
    return None


def inside(start: time, minutes: int, windows: Sequence[tuple[time, time]]) -> bool:
    """Whether the whole lesson lies within the windows; touching windows count as one."""
    begin, end = minute(start), minute(start) + minutes
    reached = None
    for opens, closes in sorted(windows):
        low, high = minute(opens), minute(closes)
        if reached is None or low > reached:
            if low > begin:
                break
            reached = high if high > begin else None
        else:
            reached = max(reached, high)
        if reached is not None and reached >= end:
            return True
    return False


def hours_rule(
    start: time,
    minutes: int,
    availability: Sequence[tuple[time, time]],
    opening: Sequence[tuple[time, time]],
) -> Violation | None:
    if not inside(start, minutes, opening):
        return Violation("outside_opening_hours")
    if not inside(start, minutes, availability):
        return Violation("outside_availability")
    return None


def age_on(birth_date: date, day: date) -> int:
    before_birthday = (day.month, day.day) < (birth_date.month, birth_date.day)
    return day.year - birth_date.year - before_birthday


def group_rule(
    taken: int,
    size_limit: int,
    birth_date: date,
    min_age: int,
    max_age: int,
    term_first_day: date,
) -> Violation | None:
    if taken >= size_limit:
        return Violation("group_full")
    if not min_age <= age_on(birth_date, term_first_day) <= max_age:
        return Violation("age_outside_range")
    return None
