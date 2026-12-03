"""What a concert occupies: the hall and the teachers in the program, for its hours."""

from datetime import date, time

from app.domain.timetable import Booking


def minutes(starts: time, ends: time) -> int:
    return (ends.hour - starts.hour) * 60 + ends.minute - starts.minute


def bookings(
    day: date,
    starts: time,
    ends: time,
    hall: object,
    building: object,
    teachers: set[object],
) -> list[Booking]:
    """One for each program teacher, who is in the hall, and one for the hall by itself."""
    label = f"concert {day:%d.%m.%Y} {starts:%H:%M}"
    return [
        Booking(day, starts, minutes(starts, ends), teacher, hall, building, frozenset(), label)
        for teacher in [*sorted(teachers, key=str), object()]
    ]
