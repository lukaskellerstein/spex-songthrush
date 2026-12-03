"""Nobody and nothing is in two places at the same time."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

TRAVEL_MINUTES = 30


@dataclass(frozen=True)
class Busy:
    date: date
    start: int
    end: int
    teacher_id: str | None = None
    room_id: str | None = None
    building_id: str | None = None
    children: frozenset = frozenset()
    source: tuple = ("", "")  # (kind, id)


def clash(a: Busy, b: Busy) -> str | None:
    """Why `a` and `b` cannot both happen, or None."""
    if a.date != b.date:
        return None
    overlap = a.start < b.end and b.start < a.end
    if overlap:
        if a.room_id and a.room_id == b.room_id:
            return "room_busy"
        if a.teacher_id and a.teacher_id == b.teacher_id:
            return "teacher_busy"
        if a.children & b.children:
            return "student_busy"
    if a.teacher_id and a.teacher_id == b.teacher_id and a.building_id != b.building_id:
        gap = b.start - a.end if a.end <= b.start else a.start - b.end
        if gap < TRAVEL_MINUTES:
            return "teacher_travel"
    return None


def first_clash(candidates: Iterable[Busy], others: Iterable[Busy]) -> tuple[str, Busy, Busy] | None:
    by_date: dict[date, list[Busy]] = {}
    for other in others:
        by_date.setdefault(other.date, []).append(other)
    for candidate in sorted(candidates, key=lambda c: (c.date, c.start)):
        for other in by_date.get(candidate.date, []):
            reason = clash(candidate, other)
            if reason:
                return reason, candidate, other
    return None
