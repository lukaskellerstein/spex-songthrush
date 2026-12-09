"""The boundaries of the summer course rules (specs/003-summer-course/data-model.md)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.domain import summer as rules

pytestmark = pytest.mark.unit

FIRST = date(2027, 7, 12)
NINE = time(9)
SECOND = timedelta(seconds=1)


def test_five_days_in_a_row():
    assert rules.days(FIRST) == [date(2027, 7, d) for d in (12, 13, 14, 15, 16)]


def test_decided_at_nine_in_prague_a_week_before():
    # Summer time: 9:00 in Prague is 7:00 UTC.
    assert rules.decide_at(FIRST, NINE) == datetime(2027, 7, 5, 7, tzinfo=UTC)


@pytest.mark.parametrize(
    "born, fits",
    [
        (date(2020, 7, 13), False),  # turns 7 the day after the first morning
        (date(2020, 7, 12), True),  # turns 7 on it
        (date(2014, 7, 13), True),  # still 12
        (date(2014, 7, 12), False),  # turns 13 on it
    ],
)
def test_age_on_the_first_morning(born, fits):
    assert rules.age_fits(born, FIRST, 7, 12) is fits


def test_a_live_hold_takes_a_place_and_an_expired_one_does_not():
    now = datetime(2027, 4, 1, tzinfo=UTC)
    booked = [("booked", None)] * 10
    others = [("lapsed", None), ("given_up", None), ("cancelled", None), ("refused", None)]
    assert rules.places_taken(booked + others + [("held", now + SECOND)], now) == 11
    assert rules.places_taken(booked + [("held", now)], now) == 10


def test_booking_is_open_until_the_first_morning():
    start = rules.starts_at(FIRST, NINE)
    for state in ("published", "going_ahead"):
        assert rules.booking_open(state, FIRST, NINE, start - SECOND)
        assert not rules.booking_open(state, FIRST, NINE, start)
    for state in ("draft", "cancelled"):
        assert not rules.booking_open(state, FIRST, NINE, start - timedelta(days=30))


def test_a_place_can_be_given_up_until_the_decision():
    decision = rules.decide_at(FIRST, NINE)
    assert rules.can_give_up("booked", FIRST, NINE, decision - SECOND)
    assert not rules.can_give_up("booked", FIRST, NINE, decision)
    assert not rules.can_give_up("held", FIRST, NINE, decision - SECOND)


def test_five_children_are_too_few_and_six_are_enough():
    assert not rules.enough(5, 6)
    assert rules.enough(6, 6)
