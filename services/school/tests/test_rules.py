"""The domain rules, directly."""

import uuid
from datetime import date, time, timedelta
from types import SimpleNamespace

import pytest

from app import rules


@pytest.mark.parametrize(
    "year, easter",
    [
        (2000, date(2000, 4, 23)),
        (2026, date(2026, 4, 5)),
        (2027, date(2027, 3, 28)),
        (2038, date(2038, 4, 25)),
        (2285, date(2285, 3, 22)),
    ],
)
def test_easter(year, easter):
    assert rules.easter_sunday(year) == easter


def test_public_holidays():
    fixed = "01-01 05-01 05-08 07-05 07-06 09-28 10-28 11-17 12-24 12-25 12-26".split()
    easter = ["03-26", "03-29"]  # Good Friday and Easter Monday 2027
    assert rules.public_holidays(2027) == {
        date.fromisoformat(f"2027-{day}") for day in fixed + easter
    }


def _range(first: str, last: str | None = None):
    return date.fromisoformat(first), date.fromisoformat(last or first)


# The school year 2026/27 of PRD decision D10.
D10_TERMS = [_range("2026-09-01", "2027-01-31"), _range("2027-02-01", "2027-06-30")]
D10_BREAKS = [
    _range("2026-10-29", "2026-10-30"),
    _range("2026-12-23", "2027-01-03"),
    _range("2027-01-29"),
    _range("2027-03-08", "2027-03-12"),
    _range("2027-03-25"),
]


def _every_day(first: date, last: date):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=1)


def test_the_calendar_of_2026_27():
    assert rules.terms_valid(D10_TERMS)
    free_first_term = """
        2026-09-28 2026-10-28 2026-10-29 2026-10-30 2026-11-17
        2026-12-23 2026-12-24 2026-12-25 2026-12-26 2026-12-28 2026-12-29 2026-12-30
        2026-12-31 2027-01-01 2027-01-02 2027-01-29
    """.split()
    free_second_term = """
        2027-03-08 2027-03-09 2027-03-10 2027-03-11 2027-03-12 2027-03-25 2027-03-26
        2027-03-29 2027-05-01 2027-05-08
    """.split()
    for (start, end), free in zip(D10_TERMS, (free_first_term, free_second_term), strict=True):
        monday_to_saturday = [d for d in _every_day(start, end) if d.weekday() < 6]
        expected = [d for d in monday_to_saturday if str(d) not in free]
        assert len(monday_to_saturday) - len(expected) == len(free)
        assert rules.teaching_dates(start, end, D10_BREAKS, rules.teaching_weekdays([])) == expected


def test_a_weekly_lesson_skips_free_days():
    start, end = D10_TERMS[1]
    thursdays = rules.lesson_dates(start, end, 3, D10_BREAKS)
    assert thursdays[0] == date(2027, 2, 4)
    assert date(2027, 3, 11) not in thursdays and date(2027, 3, 25) not in thursdays
    assert date(2027, 3, 18) in thursdays
    assert len(thursdays) == 21 - 2  # 4 February to 24 June
    assert all(d.weekday() == 3 for d in thursdays)


def test_sunday_counts_only_when_a_building_opens_then():
    week = _range("2026-09-07", "2026-09-13")
    assert len(rules.teaching_dates(*week, [], rules.teaching_weekdays([0, 1]))) == 6
    assert len(rules.teaching_dates(*week, [], rules.teaching_weekdays([6]))) == 7


def test_the_last_possible_date_does_not_overflow():
    assert rules.teaching_dates(date.max, date.max, [], range(7)) == [date.max]


@pytest.mark.parametrize(
    "first, second, valid",
    [
        (("2026-09-01", "2027-01-31"), ("2027-02-01", "2027-06-30"), True),
        (("2027-01-31", "2026-09-01"), ("2027-02-01", "2027-06-30"), False),  # reversed term
        (("2027-02-01", "2027-06-30"), ("2026-09-01", "2027-01-31"), False),  # wrong order
        (("2026-09-01", "2027-02-01"), ("2027-02-01", "2027-06-30"), False),  # overlap
        (("2026-09-01", "2027-01-31"), ("2027-02-01", "2027-10-05"), True),  # 400 days
        (("2026-09-01", "2027-01-31"), ("2027-02-01", "2027-10-06"), False),  # 401 days
    ],
)
def test_terms(first, second, valid):
    assert rules.terms_valid([_range(*first), _range(*second)]) is valid


@pytest.mark.parametrize(
    "other, overlaps",
    [
        (("2027-06-30", "2027-08-01"), True),  # shares the last day
        (("2027-07-01", "2027-08-01"), False),  # starts the day after
        (("2026-08-01", "2026-09-01"), True),  # shares the first day
        (("2026-08-01", "2026-08-31"), False),  # ends the day before
        (("2026-10-01", "2026-10-02"), True),  # inside
    ],
)
def test_ranges_overlap(other, overlaps):
    year = _range("2026-09-01", "2027-06-30")
    assert rules.ranges_overlap(year, _range(*other)) is overlaps
    assert rules.ranges_overlap(_range(*other), year) is overlaps


def test_holidays_between_includes_both_ends_across_years():
    assert rules.holidays_between(*_range("2026-12-25", "2027-01-01")) == [
        date(2026, 12, 25),
        date(2026, 12, 26),
        date(2027, 1, 1),
    ]
    assert rules.holidays_between(*_range("2026-09-01", "2026-09-27")) == []


def test_breaks_lie_inside_the_year():
    year = _range("2026-09-01", "2027-06-30")
    assert rules.break_valid(_range("2026-09-01", "2027-06-30"), year)
    assert rules.break_valid(_range("2027-01-29"), year)
    assert not rules.break_valid(_range("2027-01-30", "2027-01-29"), year)
    assert not rules.break_valid(_range("2026-08-31", "2026-09-02"), year)
    assert not rules.break_valid(_range("2027-06-30", "2027-07-01"), year)


def test_opening_hours():
    assert rules.hours_valid([(0, time(13), time(20)), (5, time(9), time(13))])
    assert rules.hours_valid([])
    assert not rules.hours_valid([(0, time(13), time(13))])
    assert not rules.hours_valid([(0, time(13), time(12))])
    assert not rules.hours_valid([(0, time(9), time(10)), (0, time(13), time(14))])


HOUSE, GARDEN = uuid.uuid4(), uuid.uuid4()
HOURS = {HOUSE: {0: (time(13), time(20))}, GARDEN: {0: (time(14), time(19))}}


def _slot(start, end, building=HOUSE, weekday=0):
    return SimpleNamespace(
        building_id=building,
        weekday=weekday,
        start=time.fromisoformat(start),
        end=time.fromisoformat(end),
    )


@pytest.mark.parametrize(
    "slots, problem",
    [
        ([_slot("13:00", "20:00")], None),
        ([_slot("13:00", "15:00"), _slot("15:00", "17:00")], None),  # touching
        ([_slot("14:00", "16:00"), _slot("14:00", "16:00", GARDEN)], None),  # two buildings
        ([_slot("15:00", "15:00")], "hours_invalid"),
        ([_slot("16:00", "15:00")], "hours_invalid"),
        ([_slot("12:59", "15:00")], "availability_outside_hours"),
        ([_slot("19:00", "20:01")], "availability_outside_hours"),
        ([_slot("14:00", "15:00", weekday=1)], "availability_outside_hours"),
        ([_slot("13:00", "15:00"), _slot("14:59", "16:00")], "availability_overlap"),
        ([_slot("13:00", "19:00"), _slot("14:00", "15:00")], "availability_overlap"),
    ],
)
def test_availability(slots, problem):
    assert rules.availability_problem(slots, HOURS) == problem


def test_age_range():
    assert rules.age_range_valid(4, 6) and rules.age_range_valid(5, 5)
    assert rules.age_range_valid(None, 6) and rules.age_range_valid(4, None)
    assert not rules.age_range_valid(7, 6)


def _room(capacity=2, piano=False, grand_piano=False, drum_kit=False):
    return SimpleNamespace(
        capacity=capacity, piano=piano, grand_piano=grand_piano, drum_kit=drum_kit
    )


def _course(instrument=None, size_limit=None, kind="individual"):
    return SimpleNamespace(kind=kind, instrument=instrument, size_limit=size_limit)


def test_room_suitability():
    bare = _room()
    assert not rules.room_suits(_course("piano"), bare)
    assert rules.room_suits(_course("piano"), _room(piano=True))
    assert rules.room_suits(_course("piano"), _room(grand_piano=True))
    assert not rules.room_suits(_course("drums"), _room(piano=True, grand_piano=True))
    assert rules.room_suits(_course("drums"), _room(drum_kit=True))
    for instrument in ("violin", "cello", "guitar", "flute", "singing"):
        assert rules.room_suits(_course(instrument), bare)
    group = _course(kind="group", size_limit=8)
    assert not rules.room_suits(group, _room(capacity=7))
    assert rules.room_suits(group, _room(capacity=8))
    assert not rules.room_suits(_course(kind="group"), _room(capacity=100))  # limit not set
