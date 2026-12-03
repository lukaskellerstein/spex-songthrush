from datetime import date

import pytest

from app.domain.calendar import lesson_dates

pytestmark = pytest.mark.unit


def test_holidays_and_breaks_are_skipped():
    # Wednesdays of autumn 2026: 28 October is a public holiday.
    closed = {date(2026, 10, 28), date(2026, 11, 17)}
    dates = lesson_dates(2, date(2026, 10, 14), date(2026, 11, 11), closed)
    assert dates == [date(2026, 10, 14), date(2026, 10, 21), date(2026, 11, 4), date(2026, 11, 11)]


def test_both_term_ends_are_included():
    # 1 September 2026 and 26 January 2027 are Tuesdays.
    dates = lesson_dates(1, date(2026, 9, 1), date(2027, 1, 26), set())
    assert dates[0] == date(2026, 9, 1) and dates[-1] == date(2027, 1, 26)
    assert len(dates) == 22


def test_no_lessons_when_term_has_no_such_day():
    assert lesson_dates(0, date(2026, 9, 1), date(2026, 9, 4), set()) == []
