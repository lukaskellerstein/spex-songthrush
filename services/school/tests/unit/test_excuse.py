from datetime import date, time, timedelta

import pytest

from app.domain import attendance
from common import clock

pytestmark = pytest.mark.unit

# A Friday at 15:00 (spec US4, scenarios 1 and 2), and the Mondays after both clock changes.
LESSONS = [date(2026, 9, 11), date(2026, 10, 26), date(2027, 3, 29)]


@pytest.mark.parametrize("day", LESSONS)
def test_exactly_24_real_hours_is_in_time_and_one_minute_less_is_not(day):
    starts = clock.prague_instant(day, time(15))
    assert attendance.in_time(starts, starts - timedelta(hours=24))
    assert not attendance.in_time(starts, starts - timedelta(hours=23, minutes=59))


def test_across_the_autumn_change_the_wall_clock_says_otherwise():
    # Clocks go back on 25 October: the day before, 16:00 is 24 real hours ahead of 15:00.
    starts = clock.prague_instant(date(2026, 10, 25), time(15))
    assert attendance.in_time(starts, clock.prague_instant(date(2026, 10, 24), time(16)))
    assert not attendance.in_time(starts, clock.prague_instant(date(2026, 10, 24), time(16, 1)))


def test_across_the_spring_change():
    starts = clock.prague_instant(date(2027, 3, 28), time(15))
    assert attendance.in_time(starts, clock.prague_instant(date(2027, 3, 27), time(14)))
    assert not attendance.in_time(starts, clock.prague_instant(date(2027, 3, 27), time(14, 1)))


@pytest.mark.parametrize(
    ("excused", "expected"),
    [
        (None, {"attended", "excused", "not_excused", "cancelled_teacher"}),
        (True, {"attended", "excused", "cancelled_teacher"}),
        (False, {"attended", "not_excused", "cancelled_teacher"}),
    ],
)
def test_a_recorded_excuse_fixes_excused_or_not(excused, expected):
    assert attendance.allowed_marks(excused) == expected
