"""Rules about lessons as pure functions (AD-13): time, months, make-ups, money back.

A lesson's date and time are Prague wall-clock; "started" and "24 hours before" compare
real moments, so a change to or from summer time counts as it should.
"""

import re
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from songthrush_common import clock

from . import rules

NOTICE = timedelta(hours=24)

_MONTH = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")


def _until(day: date, start: time, now: datetime) -> timedelta:
    """The real time from `now` to a school wall-clock date and time (negative: past).

    `now` is taken to UTC first: within one time zone Python would count wall-clock
    hours, which are not real ones across a change of the clocks.
    """
    return datetime.combine(day, start, clock.PRAGUE) - now.astimezone(UTC)


def has_started(day: date, start: time, now: datetime) -> bool:
    return _until(day, start, now) <= timedelta()


def in_time(day: date, start: time, now: datetime) -> bool:
    """At least 24 hours before the start; exactly 24 counts as in time."""
    return _until(day, start, now) >= NOTICE


def excuse_mark(day: date, start: time, now: datetime) -> str:
    return "excused" if in_time(day, start, now) else "not_excused"


# --- weekly times that change ------------------------------------------------------------


@dataclass(frozen=True)
class Slot:
    """A weekly time: with whom, where and when."""

    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: int
    start: time


# The weekly times that applied before a date, as (until, slot).
Past = Sequence[tuple[date, Slot]]


def week_of(day: date) -> date:
    """The Monday of the date's ISO week."""
    return day - timedelta(days=day.weekday())


def slot_on(day: date, past: Past, current: Slot) -> Slot:
    """The weekly time that applies on `day`: the first past one that lasts beyond it."""
    for until, slot in sorted(past, key=lambda entry: entry[0]):
        if day < until:
            return slot
    return current


def lesson_day(week: date, past: Past, current: Slot) -> date:
    """The day of the lesson of the week starting on `week` (a Monday): under the weekly
    time in force on it."""
    for day in (week + timedelta(days=n) for n in range(7)):
        if slot_on(day, past, current).weekday == day.weekday():
            return day
    return week + timedelta(days=slot_on(week, past, current).weekday)


def slot_dates(
    first: date,
    last: date,
    breaks: Sequence[tuple[date, date]],
    past: Past,
    current: Slot,
) -> dict[date, Slot]:
    """The lesson dates from `first` to `last`, each with the weekly time of that date."""
    found = {}
    for weekday in {slot.weekday for slot in (current, *(s for _, s in past))}:
        for day in rules.lesson_dates(first, last, weekday, breaks):
            slot = slot_on(day, past, current)
            if slot.weekday == weekday:
                found[day] = slot
    return dict(sorted(found.items()))


def effective_date(since: date, old: Slot, new: Slot, now: datetime) -> date:
    """From when a change asked for `since` applies.

    `since` itself if in its week both the old and the new day are still to come;
    otherwise that whole week keeps the old time and the change starts next Monday, so a
    week never has two lessons or none.
    """
    monday = week_of(since)
    for slot in (old, new):
        day = monday + timedelta(days=slot.weekday)
        if day < since or has_started(day, slot.start, now):
            return monday + timedelta(days=7)
    return since


def releases(
    *, origin: str, mark: str | None, source_status: str, source_cancelled_by: str | None
) -> bool:
    """Whether a marked make-up leaves the entitlement: it was excused and what it makes
    up was cancelled by the teacher or the school. Attended and not excused use it up."""
    return (
        origin == "makeup"
        and mark == "excused"
        and source_status == "cancelled"
        and source_cancelled_by in ("teacher", "school")
    )


# --- months ------------------------------------------------------------------------------


def month_of(day: date) -> str:
    return day.strftime("%Y-%m")


def month_bounds(month: str) -> tuple[date, date] | None:
    """The first and last day of "YYYY-MM", or None if it is not a month."""
    if not _MONTH.fullmatch(month):
        return None
    year, number = int(month[:4]), int(month[5:])
    if year < 1 or year >= date.max.year:
        return None
    first = date(year, number, 1)
    following = date(year + number // 12, number % 12 + 1, 1)
    return first, following - timedelta(days=1)


def months_between(start: date, end: date) -> list[str]:
    """Every month that has a day from `start` to `end`."""
    months = []
    year, number = start.year, start.month
    while (year, number) <= (end.year, end.month):
        months.append(f"{year:04d}-{number:02d}")
        year, number = year + number // 12, number % 12 + 1
    return months


# --- make-up entitlements ----------------------------------------------------------------


def source_reason(
    *,
    kind: str,
    origin: str,
    status: str,
    cancelled_by: str | None,
    mark: str | None,
) -> str | None:
    """Why a missed lesson may be made up: "cancelled", "excused" or not at all.

    Only individual regular lessons. A cancellation beats a parent's excuse.
    """
    if kind != "individual" or origin != "regular":
        return None
    if status == "cancelled":
        return "cancelled" if cancelled_by in ("teacher", "school") else None
    return "excused" if mark == "excused" else None


@dataclass(frozen=True)
class Source:
    """A missed lesson: whose, of which course and term, why, and whether it is booked."""

    lesson_id: uuid.UUID
    student_id: uuid.UUID
    course_id: uuid.UUID
    term_id: uuid.UUID
    day: date
    reason: str | None  # source_reason
    booked: bool  # a make-up lesson of it is scheduled, taken or still to come

    @property
    def key(self) -> tuple:
        return (self.student_id, self.course_id, self.term_id)


def qualifies(source: Source, sources: Collection[Source]) -> bool:
    """Whether `source` may have a make-up, its own booking apart.

    Cancelled ones always; excused ones once per student, course and term.
    """
    if source.reason == "excused":
        return not any(
            other.booked and other.reason == "excused" and other.key == source.key
            for other in sources
            if other.lesson_id != source.lesson_id
        )
    return source.reason == "cancelled"


def can_book(source: Source, sources: Collection[Source]) -> bool:
    return not source.booked and qualifies(source, sources)


def entitlements(sources: Sequence[Source]) -> list[Source]:
    """What the family may book now: each cancelled one, one excused per course and term."""
    found, excused = [], set()
    for source in sorted(sources, key=lambda s: (s.day, str(s.lesson_id))):
        if not can_book(source, sources):
            continue
        if source.reason == "excused":
            if source.key in excused:
                continue
            excused.add(source.key)
        found.append(source)
    return found


# --- money back --------------------------------------------------------------------------


def refund_amount(term_price: int, lessons_total: int) -> int:
    """One lesson of the term, in whole CZK rounded down (D8)."""
    return term_price // lessons_total


def refund_state(booked_marks: Sequence[str | None]) -> str:
    """For a cancelled lesson of an ended term, from the marks of its scheduled make-ups.

    "due" without one; "none" if one took place (any mark uses it up); "wait" while it
    is not marked.
    """
    if not booked_marks:
        return "due"
    return "none" if any(mark is not None for mark in booked_marks) else "wait"
