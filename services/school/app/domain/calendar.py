"""Which dates a weekly lesson has in a term (FR-017)."""

from collections.abc import Collection
from datetime import date, timedelta


def lesson_dates(
    weekday: int, first_day: date, last_day: date, closed: Collection[date]
) -> list[date]:
    """Every date of the weekday (0 = Monday) from first to last day, both included."""
    day = first_day + timedelta(days=(weekday - first_day.weekday()) % 7)
    dates = []
    while day <= last_day:
        if day not in closed:
            dates.append(day)
        day += timedelta(days=7)
    return dates
