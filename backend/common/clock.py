"""The one place that reads the current time. Rules that depend on dates use it."""

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

PRAGUE = ZoneInfo("Europe/Prague")
_fixed: datetime | None = None


def set_now(value: datetime | None) -> None:
    """Fix the current time (tests). A value without a zone is Prague time."""
    global _fixed
    if value is not None and value.tzinfo is None:
        value = value.replace(tzinfo=PRAGUE)
    _fixed = value


def now() -> datetime:
    if _fixed is not None:
        return _fixed.astimezone(PRAGUE)
    env = os.environ.get("SONGTHRUSH_NOW")
    if env:
        value = datetime.fromisoformat(env)
        return value.replace(tzinfo=PRAGUE) if value.tzinfo is None else value.astimezone(PRAGUE)
    return datetime.now(PRAGUE)


def today() -> date:
    return now().date()
