"""Times of day are minutes from midnight in the database and "HH:MM" in the API."""

from datetime import date, datetime, timedelta
from typing import Annotated

from pydantic import BeforeValidator, PlainSerializer

from common.clock import PRAGUE


def to_minutes(value: object) -> object:
    if isinstance(value, str):
        hours, _, minutes = value.partition(":")
        total = int(hours) * 60 + int(minutes)
        if not (0 <= total < 24 * 60 and 0 <= int(minutes) < 60):
            raise ValueError("not a time of day")
        return total
    return value


def text(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


TimeOfDay = Annotated[int, BeforeValidator(to_minutes), PlainSerializer(text)]


def moment(day: date, minutes: int) -> datetime:
    return datetime(day.year, day.month, day.day, minutes // 60, minutes % 60, tzinfo=PRAGUE)


def easter_sunday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    length = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * length) // 433
    month = (h + length - 7 * m + 90) // 25
    return date(year, month, (h + length - 7 * m + 33 * month + 19) % 32)


def czech_holidays(year: int) -> dict[date, str]:
    fixed = [
        (1, 1, "Nový rok"), (5, 1, "Svátek práce"), (5, 8, "Den vítězství"),
        (7, 5, "Cyril a Metoděj"), (7, 6, "Jan Hus"), (9, 28, "Den české státnosti"),
        (10, 28, "Vznik Československa"), (11, 17, "Den boje za svobodu"),
        (12, 24, "Štědrý den"), (12, 25, "1. svátek vánoční"), (12, 26, "2. svátek vánoční"),
    ]
    easter = easter_sunday(year)
    days = {date(year, m, d): name for m, d, name in fixed}
    days[easter - timedelta(days=2)] = "Velký pátek"
    days[easter + timedelta(days=1)] = "Velikonoční pondělí"
    return days
