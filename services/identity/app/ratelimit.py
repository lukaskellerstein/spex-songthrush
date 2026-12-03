"""Counted attempts per key in a sliding window, serialised per key."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.db import advisory_xact_lock
from songthrush_common.errors import ApiError

from . import rules
from .models import RateEvent


def exceeded(session: Session, limits: dict[str, int]) -> bool:
    """Lock every key until the transaction ends; True if any has used up its limit."""
    for key in sorted(limits):  # one order everywhere, so no deadlock
        advisory_xact_lock(session, f"rate:{key}")
    since = clock.now() - rules.RATE_WINDOW
    for key, limit in limits.items():
        count = session.scalar(
            select(func.count())
            .select_from(RateEvent)
            .where(RateEvent.key == key, RateEvent.created_at > since)
        )
        if count >= limit:
            return True
    return False


def record(session: Session, keys) -> None:
    session.add_all(RateEvent(key=key) for key in keys)


def too_many_attempts() -> ApiError:
    minutes = int(rules.RATE_WINDOW.total_seconds() // 60)
    return ApiError(429, "too_many_attempts", "Too many attempts", minutes=minutes)
