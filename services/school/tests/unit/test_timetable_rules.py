"""Boundaries of every FR-018 rule."""

from datetime import date, time

import pytest

from app.domain import timetable as rules
from app.domain.timetable import Booking, Room

pytestmark = pytest.mark.unit

DAY = date(2026, 9, 7)


def booking(start, minutes=45, **change) -> Booking:
    values = {
        "day": DAY,
        "start": time.fromisoformat(start),
        "minutes": minutes,
        "teacher": "t1",
        "room": "r1",
        "building": "main",
        "students": frozenset({"s1"}),
        "label": "other lesson",
    }
    return Booking(**(values | change))


def rule(new: Booking, *others: Booking) -> str | None:
    found = rules.clash(new, others)
    return found.rule if found else None


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"room": "r2", "students": frozenset({"s2"})}, "teacher_busy"),
        ({"teacher": "t2", "students": frozenset({"s2"})}, "room_busy"),
        ({"teacher": "t2", "room": "r2"}, "student_busy"),
        ({"teacher": "t2", "room": "r2", "students": frozenset({"s2"})}, None),
    ],
)
def test_one_minute_overlap_is_refused_and_touching_is_allowed(change, expected):
    existing = booking("15:00")  # until 15:45
    assert rule(booking("15:44", **change), existing) == expected
    assert rule(booking("14:16", **change), existing) == expected
    assert rule(booking("15:45", **change), existing) is None
    assert rule(booking("14:15", **change), existing) is None


def test_another_day_never_clashes():
    assert rule(booking("15:00", day=date(2026, 9, 14)), booking("15:00")) is None


@pytest.mark.parametrize(("start", "expected"), [("16:14", "travel_time"), ("16:15", None)])
def test_thirty_minutes_to_change_building(start, expected):
    existing = booking("15:00")  # until 15:45
    other = {"room": "r2", "building": "garden", "students": frozenset({"s2"})}
    assert rule(booking(start, **other), existing) == expected


def test_thirty_minutes_before_the_other_building_too():
    existing = booking("15:00")
    other = {"room": "r2", "building": "garden", "students": frozenset({"s2"})}
    assert rule(booking("13:46", **other), existing) == "travel_time"  # ends 14:31
    assert rule(booking("13:45", **other), existing) is None  # ends 14:30


def test_the_same_building_needs_no_gap():
    assert rule(booking("15:45", students=frozenset({"s2"})), booking("15:00")) is None


ROOM = Room(capacity=6, has_piano=False, has_grand=False, is_drum_room=False)


@pytest.mark.parametrize(
    ("instrument", "room", "size", "expected"),
    [
        ("drums", ROOM, 1, "needs_drum_room"),
        ("drums", Room(6, False, False, True), 1, None),
        ("piano", ROOM, 1, "needs_piano"),
        ("piano", Room(6, True, False, False), 1, None),
        ("piano", Room(6, False, True, False), 1, None),
        (None, ROOM, 6, None),
        (None, ROOM, 7, "room_too_small"),
    ],
)
def test_room_rules(instrument, room, size, expected):
    found = rules.room_rule(instrument, room, size)
    assert (found.rule if found else None) == expected


def window(start, end):
    return time.fromisoformat(start), time.fromisoformat(end)


@pytest.mark.parametrize(
    ("start", "expected"),
    [("12:59", False), ("13:00", True), ("17:15", True), ("17:16", False)],
)
def test_lesson_must_lie_inside_the_hours(start, expected):
    windows = [window("13:00", "15:00"), window("15:00", "18:00")]  # touching windows join
    assert rules.inside(time.fromisoformat(start), 45, windows) is expected


def test_a_gap_between_windows_is_outside():
    windows = [window("13:00", "15:00"), window("15:30", "18:00")]
    assert not rules.inside(time(14, 45), 45, windows)


def test_hours_rule_names_which_hours():
    open_all_day = [window("08:00", "20:00")]
    morning = [window("08:00", "12:00")]
    assert rules.hours_rule(time(15), 45, morning, open_all_day).rule == "outside_availability"
    assert rules.hours_rule(time(15), 45, open_all_day, morning).rule == "outside_opening_hours"
    assert rules.hours_rule(time(15), 45, open_all_day, open_all_day) is None


@pytest.mark.parametrize(("taken", "expected"), [(5, None), (6, "group_full")])
def test_group_size_limit(taken, expected):
    found = rules.group_rule(taken, 6, date(2018, 1, 1), 7, 9, date(2026, 9, 1))
    assert (found.rule if found else None) == expected


@pytest.mark.parametrize(
    ("born", "expected"),
    [
        (date(2019, 9, 1), None),  # 7 on the first day of term
        (date(2019, 9, 2), "age_outside_range"),
        (date(2016, 9, 2), None),  # still 9
        (date(2016, 9, 1), "age_outside_range"),  # 10 that day
    ],
)
def test_age_on_first_day_of_term(born, expected):
    found = rules.group_rule(0, 6, born, 7, 9, date(2026, 9, 1))
    assert (found.rule if found else None) == expected
