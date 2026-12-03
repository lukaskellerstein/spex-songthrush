"""Teachers' pay for a month: hours times the rate of the lesson's date (FR-036)."""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Taught:
    teacher: Hashable
    kind: str  # individual, group
    minutes: int
    day: date


@dataclass(frozen=True)
class Rate:
    teacher: Hashable
    kind: str
    per_hour: int
    valid_from: date


@dataclass
class PayLine:
    teacher: Hashable
    individual_minutes: int = 0
    individual_pay: int = 0
    group_minutes: int = 0
    group_pay: int = 0


def pay(
    lessons: Sequence[Taught], rates: Sequence[Rate]
) -> tuple[list[PayLine], list[tuple[Hashable, str]]]:
    """Returns the lines and who has no rate. Each sum is rounded down once, at the end."""
    minutes: dict[tuple[Hashable, str], int] = {}
    crowns: dict[tuple[Hashable, str], int] = {}  # sixtieths of a crown
    missing = set()
    for lesson in lessons:
        key = (lesson.teacher, lesson.kind)
        valid = [r for r in rates if (r.teacher, r.kind) == key and r.valid_from <= lesson.day]
        if not valid:
            missing.add(key)
            continue
        rate = max(valid, key=lambda r: r.valid_from)
        minutes[key] = minutes.get(key, 0) + lesson.minutes
        crowns[key] = crowns.get(key, 0) + lesson.minutes * rate.per_hour
    lines: dict[Hashable, PayLine] = {}
    for (teacher, kind), total in minutes.items():
        line = lines.setdefault(teacher, PayLine(teacher))
        setattr(line, f"{kind}_minutes", total)
        setattr(line, f"{kind}_pay", crowns[(teacher, kind)] // 60)
    ordered = sorted(lines.values(), key=lambda x: str(x.teacher))
    return ordered, sorted(missing, key=str)
