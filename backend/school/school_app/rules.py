"""The rules about excuses and make-up lessons."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

NOTICE = timedelta(hours=24)


def in_time(lesson_start: datetime, now: datetime) -> bool:
    """An excuse or a booking at least 24 hours before the lesson."""
    # Elapsed time: subtracting two local times would ignore the change to summer time.
    return lesson_start.timestamp() - now.timestamp() >= NOTICE.total_seconds()


@dataclass(frozen=True)
class Missed:
    """One individual lesson of one child, as far as make-up lessons care."""
    lesson_id: str
    course: tuple  # (child, instrument, term): "one per course in each term"
    cancelled: bool  # by the teacher or the school
    excused: bool
    has_makeup: bool  # a make-up lesson is booked or took place (not cancelled)


def makeup_rights(lessons: list[Missed]) -> dict[str, str]:
    """Which lessons may still get a make-up lesson: {lesson id: "cancelled" | "excused"}.

    Cancelled by the teacher or the school: always. Excused: one per course and term.
    Not excused: never.
    """
    used = {m.course for m in lessons if m.has_makeup and m.excused and not m.cancelled}
    rights = {}
    for m in lessons:
        if m.has_makeup:
            continue
        if m.cancelled:
            rights[m.lesson_id] = "cancelled"
        elif m.excused and m.course not in used:
            rights[m.lesson_id] = "excused"
    return rights


def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))
