"""The only source of "now" (AD-6). Tests override it with `freeze`."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

PRAGUE = ZoneInfo("Europe/Prague")

_frozen: datetime | None = None


def now() -> datetime:
    """The current moment, timezone-aware UTC."""
    return _frozen if _frozen is not None else datetime.now(UTC)


def today() -> date:
    """Today's date on the school's wall clock."""
    return now().astimezone(PRAGUE).date()


def set_now(moment: datetime) -> None:
    if moment.tzinfo is None:
        raise ValueError("the moment must be timezone-aware")
    global _frozen
    _frozen = moment.astimezone(UTC)


def advance(delta: timedelta) -> None:
    set_now(now() + delta)


def reset() -> None:
    global _frozen
    _frozen = None


@contextmanager
def freeze(moment: datetime) -> Iterator[None]:
    global _frozen
    before = _frozen
    set_now(moment)
    try:
        yield
    finally:
        _frozen = before
