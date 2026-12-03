"""The only source of time. Tests and walk-throughs can move it (research R7)."""

import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PRAGUE = ZoneInfo("Europe/Prague")


def _offset() -> timedelta:
    if os.environ.get("SONGTHRUSH_TEST_CLOCK") != "1":
        return timedelta()
    path = Path(os.environ.get("SONGTHRUSH_CLOCK_FILE", "/clock/offset"))
    try:
        return timedelta(seconds=float(path.read_text().strip()))
    except (OSError, ValueError):
        return timedelta()


def now() -> datetime:
    return datetime.now(UTC) + _offset()


def today() -> date:
    """The calendar date in Prague."""
    return now().astimezone(PRAGUE).date()


def prague_instant(day: date, at: time) -> datetime:
    """The UTC instant of a local Prague date and time."""
    return datetime.combine(day, at, tzinfo=PRAGUE).astimezone(UTC)


def prague_date(instant: datetime) -> date:
    return instant.astimezone(PRAGUE).date()
