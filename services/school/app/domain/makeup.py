"""Make-up rights are derived from marks and bookings, never stored (FR-022, FR-024)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.domain import attendance

CANCELLED = ("cancelled_teacher", "cancelled_school")
LIVE = ("booked", "held", "forfeited")


@dataclass(frozen=True)
class Missed:
    """One student's place in the original lesson."""

    id: object
    mark: str | None
    individual: bool
    kind: str
    course: object
    term: object


@dataclass(frozen=True)
class Booking:
    """A make-up booking of the same student."""

    original: object
    state: str  # booked, held, returned, forfeited
    original_mark: str
    course: object
    term: object


def _eligible(missed: Missed) -> bool:
    return missed.individual and missed.kind == "regular"


def refusal(missed: Missed, bookings: Iterable[Booking]) -> str | None:
    """Why the missed lesson cannot be made up (None: it can)."""
    if not _eligible(missed) or missed.mark not in (*CANCELLED, "excused"):
        return "no_right"
    live = [b for b in bookings if b.state in LIVE]
    if any(b.original == missed.id for b in live):
        return "already_used"
    if missed.mark == "excused" and any(
        b.original_mark == "excused" and (b.course, b.term) == (missed.course, missed.term)
        for b in live
    ):
        return "excused_limit"
    return None


def after_parent_cancels(starts_at: datetime, now: datetime) -> str:
    return "returned" if attendance.in_time(starts_at, now) else "forfeited"


def state_for(mark: str | None, excuse_in_time: bool | None) -> str:
    """The booking's state given the mark of the make-up lesson itself."""
    if mark in CANCELLED:
        return "returned"
    if excuse_in_time is not None:
        return "returned" if excuse_in_time else "forfeited"
    return "booked" if mark is None else "held"


def never_made_up(originals: Sequence[Missed], bookings: Iterable[Booking]) -> list[Missed]:
    """Lessons cancelled by teacher or school that get money back at the term's end."""
    used = {b.original for b in bookings if b.state in ("held", "forfeited")}
    return [m for m in originals if _eligible(m) and m.mark in CANCELLED and m.id not in used]
