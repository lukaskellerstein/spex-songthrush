"""The pure rules about lessons: time, months, make-up entitlements, money back."""

import uuid
from datetime import UTC, date, datetime, time

import pytest

from app import lesson_rules as rules
from songthrush_common import clock

DAY = date(2026, 9, 7)


def prague(day, hour, minute=0, fold=0) -> datetime:
    local = datetime.combine(day, time(hour, minute), clock.PRAGUE)
    return local.replace(fold=fold).astimezone(UTC)


def test_started_from_the_first_moment():
    assert not rules.has_started(DAY, time(15), prague(DAY, 14, 59))
    assert rules.has_started(DAY, time(15), prague(DAY, 15))


@pytest.mark.parametrize(
    "now, mark",
    [
        (prague(date(2026, 9, 6), 14, 59), "excused"),
        (prague(date(2026, 9, 6), 15, 0), "excused"),  # exactly 24 hours is in time
        (prague(date(2026, 9, 6), 15, 1), "not_excused"),
        (prague(DAY, 10), "not_excused"),
    ],
)
def test_an_excuse_counts_by_24_hours(now, mark):
    assert rules.excuse_mark(DAY, time(15), now) == mark


def test_24_hours_are_real_hours_when_the_clocks_change():
    # Summer time ends 25.10.2026: that night has 25 hours.
    autumn = date(2026, 10, 25)
    assert rules.in_time(autumn, time(12), prague(date(2026, 10, 24), 13))  # 23 h on the wall
    assert not rules.in_time(autumn, time(12), prague(date(2026, 10, 24), 13, 1))
    # It begins 28.3.2027: that night has 23 hours.
    spring = date(2027, 3, 28)
    assert not rules.in_time(spring, time(12), prague(date(2027, 3, 27), 12))  # 24 h on the wall
    assert rules.in_time(spring, time(12), prague(date(2027, 3, 27), 11))


def test_months():
    assert rules.month_of(date(2027, 2, 3)) == "2027-02"
    assert rules.month_bounds("2028-02") == (date(2028, 2, 1), date(2028, 2, 29))
    assert rules.month_bounds("2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    for wrong in ("2026-13", "2026-00", "2026-1", "26-01", "0000-01", "9999-12", "x", "2026-01-01"):
        assert rules.month_bounds(wrong) is None, wrong
    assert rules.months_between(date(2026, 11, 30), date(2027, 1, 1)) == [
        "2026-11",
        "2026-12",
        "2027-01",
    ]


@pytest.mark.parametrize(
    "kind, origin, status, by, mark, reason",
    [
        ("individual", "regular", "cancelled", "teacher", None, "cancelled"),
        ("individual", "regular", "cancelled", "school", "excused", "cancelled"),
        ("individual", "regular", "scheduled", None, "excused", "excused"),
        ("individual", "regular", "scheduled", None, "not_excused", None),
        ("individual", "regular", "scheduled", None, "attended", None),
        ("individual", "regular", "scheduled", None, None, None),
        ("individual", "makeup", "cancelled", "teacher", None, None),
        ("group", "regular", "cancelled", "teacher", None, None),
        ("group", "regular", "scheduled", None, "excused", None),
    ],
)
def test_what_may_be_made_up(kind, origin, status, by, mark, reason):
    found = rules.source_reason(
        kind=kind, origin=origin, status=status, cancelled_by=by, mark=mark
    )
    assert found == reason


STUDENT, COURSE, TERM = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def source(day, reason="excused", booked=False, course=COURSE, term=TERM) -> rules.Source:
    return rules.Source(uuid.uuid4(), STUDENT, course, term, date(2026, 9, day), reason, booked)


def test_one_excused_make_up_per_course_and_term():
    one, two = source(7), source(14)
    assert rules.entitlements([two, one]) == [one]
    assert rules.can_book(one, [one, two]) and rules.can_book(two, [one, two])
    taken = source(7, booked=True)
    assert rules.entitlements([taken, two]) == []
    assert not rules.can_book(two, [taken, two])
    other_course, other_term = source(8, course=uuid.uuid4()), source(9, term=uuid.uuid4())
    assert rules.entitlements([taken, other_course, other_term]) == [other_course, other_term]


def test_a_cancelled_lesson_is_always_made_up_each():
    cancelled = [source(7, "cancelled"), source(14, "cancelled")]
    excused = source(21, booked=True)
    assert rules.entitlements([*cancelled, excused]) == cancelled
    # Their bookings do not use the excused one up.
    booked = source(28, "cancelled", booked=True)
    free = source(29)
    assert rules.entitlements([booked, free]) == [free]
    assert rules.entitlements([source(1, None), source(2, "cancelled", booked=True)]) == []


def test_money_back():
    assert rules.refund_amount(7810, 20) == 390
    assert rules.refund_amount(19, 20) == 0
    assert rules.refund_state([]) == "due"
    assert rules.refund_state([None]) == "wait"
    for mark in ("attended", "excused", "not_excused"):
        assert rules.refund_state([mark]) == "none"
