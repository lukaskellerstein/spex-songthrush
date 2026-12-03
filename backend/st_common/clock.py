"""Local school time. Every date and time in the system is Europe/Prague."""
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

PRAGUE = ZoneInfo("Europe/Prague")
_frozen: datetime | None = None


def now() -> datetime:
    """Naive Prague wall-clock time."""
    return _frozen or datetime.now(PRAGUE).replace(tzinfo=None)


def today() -> date:
    return now().date()


def freeze(moment: datetime | None) -> None:
    global _frozen
    _frozen = moment


def hours_until(day: date, at: time) -> float:
    """Real elapsed hours from now to a local moment (correct across DST)."""
    def utc(value: datetime) -> datetime:
        return value.replace(tzinfo=PRAGUE).astimezone(timezone.utc)

    return (utc(datetime.combine(day, at)) - utc(now())).total_seconds() / 3600
