"""The school calendar: Czech public holidays, breaks, and the dates of weekly lessons."""
from collections.abc import Iterable
from datetime import date, timedelta
from functools import lru_cache


# The summer course: five mornings in a row, 9:00 to 12:00.
SUMMER_DAYS = 5
SUMMER_START, SUMMER_END = 9 * 60, 12 * 60


def summer_dates(first: date) -> list[date]:
    return [first + timedelta(days=n) for n in range(SUMMER_DAYS)]


def easter_sunday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache
def czech_holidays(year: int) -> frozenset[date]:
    fixed = [(1, 1), (5, 1), (5, 8), (7, 5), (7, 6), (9, 28), (10, 28), (11, 17), (12, 24), (12, 25), (12, 26)]
    easter = easter_sunday(year)
    return frozenset([date(year, m, d) for m, d in fixed]
                     + [easter - timedelta(days=2), easter + timedelta(days=1)])


def is_free_day(day: date, breaks: Iterable[tuple[date, date]]) -> bool:
    return day in czech_holidays(day.year) or any(a <= day <= b for a, b in breaks)


def lesson_dates(weekday: int, first: date, last: date, breaks: Iterable[tuple[date, date]]) -> list[date]:
    """Every date with a lesson on `weekday` between `first` and `last`, without free days."""
    breaks = list(breaks)
    day = first + timedelta(days=(weekday - first.weekday()) % 7)
    result = []
    while day <= last:
        if not is_free_day(day, breaks):
            result.append(day)
        day += timedelta(days=7)
    return result
