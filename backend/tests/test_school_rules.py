from datetime import date, datetime, timedelta

from school_app import rules
from school_app.calendar import czech_holidays, easter_sunday, lesson_dates
from school_app.conflicts import Busy, clash
from st_common import clock

BREAKS = [(date(2026, 10, 29), date(2026, 10, 30)), (date(2026, 12, 23), date(2027, 1, 3)),
          (date(2027, 1, 29), date(2027, 1, 29)), (date(2027, 3, 8), date(2027, 3, 12)),
          (date(2027, 3, 25), date(2027, 3, 25))]


def test_easter_and_holidays():
    assert easter_sunday(2027) == date(2027, 3, 28)
    holidays = czech_holidays(2027)
    assert date(2027, 3, 26) in holidays and date(2027, 3, 29) in holidays  # Good Friday, Easter Monday
    assert date(2026, 9, 28) in czech_holidays(2026) and len(holidays) == 13


def test_lesson_dates_skip_holidays_and_breaks():
    mondays = lesson_dates(0, date(2026, 9, 1), date(2027, 1, 31), BREAKS)
    assert mondays[0] == date(2026, 9, 7) and mondays[-1] == date(2027, 1, 25)
    assert date(2026, 9, 28) not in mondays and date(2026, 12, 28) not in mondays
    thursdays = lesson_dates(3, date(2026, 9, 1), date(2027, 1, 31), BREAKS)
    assert date(2026, 10, 29) not in thursdays and date(2026, 12, 24) not in thursdays
    # The weekdays of one term do not have the same number of lessons.
    fridays = lesson_dates(4, date(2026, 9, 1), date(2027, 1, 31), BREAKS)
    assert (len(mondays), len(thursdays), len(fridays)) == (19, 19, 18)


DAY = date(2026, 10, 5)


def busy(start, end, teacher="t", room="r", building="main", children=()):
    return Busy(DAY, start, end, teacher, room, building, frozenset(children))


def test_nobody_is_in_two_places():
    a = busy(840, 885, children=["kid"])
    assert clash(a, busy(860, 900, teacher="u")) == "room_busy"
    assert clash(a, busy(860, 900, room="s")) == "teacher_busy"
    assert clash(a, busy(860, 900, teacher="u", room="s", children=["kid"])) == "student_busy"
    assert clash(a, busy(885, 930)) is None  # one ends when the next begins


def test_teacher_needs_30_minutes_between_buildings():
    first = busy(840, 885)
    assert clash(first, busy(914, 944, room="g", building="garden")) == "teacher_travel"
    assert clash(first, busy(915, 945, room="g", building="garden")) is None
    assert clash(busy(915, 945, room="g", building="garden"), busy(850, 895)) == "teacher_travel"


def missed(id, cancelled=False, excused=False, has_makeup=False, course="piano"):
    return rules.Missed(id, ("kid", course, "t1"), cancelled, excused, has_makeup)


def test_cancelled_lessons_always_get_a_makeup():
    assert rules.makeup_rights([missed("a", cancelled=True), missed("b", cancelled=True)]) == {
        "a": "cancelled", "b": "cancelled"}


def test_one_excused_makeup_per_course_and_term():
    both = [missed("a", excused=True), missed("b", excused=True), missed("c", excused=True, course="cello")]
    assert rules.makeup_rights(both) == {"a": "excused", "b": "excused", "c": "excused"}  # the parent chooses
    used = [missed("a", excused=True, has_makeup=True), missed("b", excused=True),
            missed("d", cancelled=True), missed("c", excused=True, course="cello")]
    assert rules.makeup_rights(used) == {"d": "cancelled", "c": "excused"}


def test_a_makeup_for_a_cancelled_lesson_does_not_use_up_the_excused_one():
    rows = [missed("a", cancelled=True, has_makeup=True), missed("b", excused=True)]
    assert rules.makeup_rights(rows) == {"b": "excused"}


def test_not_excused_gets_nothing():
    assert rules.makeup_rights([missed("a")]) == {}


def test_24_hours():
    start = clock.at(date(2026, 10, 6), 15 * 60)
    assert rules.in_time(start, start - timedelta(hours=24))
    assert not rules.in_time(start, start - timedelta(hours=23, minutes=59))
    # The night the clocks go back has 25 hours; elapsed time counts, not the clock face.
    assert rules.in_time(clock.at(date(2026, 10, 25), 600), datetime(2026, 10, 24, 10, 30, tzinfo=clock.TZ))


def test_age():
    assert rules.age_on(date(2020, 9, 2), date(2026, 9, 1)) == 5
    assert rules.age_on(date(2020, 9, 1), date(2026, 9, 1)) == 6
