"""School time. Every date and time in Songthrush is Brno local time."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Prague")


def now() -> datetime:
    return datetime.now(TZ)


def today() -> date:
    return now().date()


def at(day: date, minute: int) -> datetime:
    """The moment `minute` minutes after midnight on `day`."""
    return datetime.combine(day, time(minute // 60, minute % 60), tzinfo=TZ)


def hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def parse_hhmm(value: str) -> int:
    hours, minutes = value.split(":")
    result = int(hours) * 60 + int(minutes)
    if not (0 <= int(minutes) < 60 and 0 <= result < 24 * 60):
        raise ValueError(f"not a time: {value}")
    return result


def add_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February
        return day + timedelta(days=365 * years)
