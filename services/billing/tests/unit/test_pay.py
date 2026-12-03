from datetime import date

import pytest

from app.domain.pay import Rate, Taught, pay

pytestmark = pytest.mark.unit


def lesson(teacher="t", kind="individual", minutes=45, day=date(2026, 10, 5)) -> Taught:
    return Taught(teacher, kind, minutes, day)


RATES = [
    Rate("t", "individual", 400, date(2026, 1, 1)),
    Rate("t", "individual", 500, date(2026, 10, 15)),
    Rate("t", "group", 301, date(2026, 1, 1)),
]


def test_rate_of_the_lesson_date_and_group_at_group_rate():
    lines, missing = pay(
        [lesson(), lesson(day=date(2026, 10, 15)), lesson(kind="group", minutes=60)], RATES
    )
    assert missing == []
    (line,) = lines
    assert (line.individual_minutes, line.individual_pay) == (90, 675)  # 300 + 375
    assert (line.group_minutes, line.group_pay) == (60, 301)


def test_rounded_down_once_per_teacher_and_kind():
    # Three lessons of 22.5 minutes' worth of halves: only the sum is rounded.
    rates = [Rate("t", "individual", 401, date(2026, 1, 1))]
    (line,), _ = pay([lesson(minutes=30), lesson(minutes=30), lesson(minutes=30)], rates)
    assert line.individual_pay == 601  # 601.5, not 3 x 200


def test_a_lesson_without_a_rate_is_reported():
    _, missing = pay([lesson(teacher="new")], RATES)
    assert missing == [("new", "individual")]
