"""Every rule under "Make-up rights are derived" (data-model.md)."""

from datetime import timedelta

import pytest

from app.domain import makeup
from app.domain.makeup import Booking, Missed
from common import clock

pytestmark = pytest.mark.unit


def missed(mark, ident="p1", **change) -> Missed:
    values = {"individual": True, "kind": "regular", "course": "piano", "term": "t1"}
    return Missed(id=ident, mark=mark, **(values | change))


def booking(state, original="p0", mark="excused", course="piano", term="t1") -> Booking:
    return Booking(original=original, state=state, original_mark=mark, course=course, term=term)


@pytest.mark.parametrize("mark", ["cancelled_teacher", "cancelled_school", "excused"])
def test_cancelled_and_excused_give_a_right(mark):
    assert makeup.refusal(missed(mark), []) is None


@pytest.mark.parametrize("mark", ["not_excused", "attended", None])
def test_other_marks_give_none(mark):
    assert makeup.refusal(missed(mark), []) == "no_right"


def test_group_lessons_trials_and_makeup_lessons_give_none():
    assert makeup.refusal(missed("cancelled_teacher", individual=False), []) == "no_right"
    for kind in ("makeup", "trial"):
        assert makeup.refusal(missed("cancelled_teacher", kind=kind), []) == "no_right"


@pytest.mark.parametrize("state", ["booked", "held", "forfeited"])
def test_one_excused_makeup_per_course_and_term(state):
    assert makeup.refusal(missed("excused"), [booking(state)]) == "excused_limit"
    # Another course, another term, or one used for a cancelled lesson do not count.
    for other in (
        booking(state, course="violin"),
        booking(state, term="t2"),
        booking(state, mark="cancelled_teacher"),
    ):
        assert makeup.refusal(missed("excused"), [other]) is None


def test_a_returned_booking_gives_the_right_back():
    assert makeup.refusal(missed("excused"), [booking("returned")]) is None
    assert makeup.refusal(missed("excused"), [booking("returned", original="p1")]) is None


@pytest.mark.parametrize("state", ["booked", "held", "forfeited"])
def test_one_live_booking_per_missed_lesson(state):
    used = booking(state, original="p1", mark="cancelled_school")
    assert makeup.refusal(missed("cancelled_school"), [used]) == "already_used"


def test_parent_cancels_at_exactly_24_hours_or_later():
    starts = clock.now() + timedelta(days=3)
    assert makeup.after_parent_cancels(starts, starts - timedelta(hours=24)) == "returned"
    late = starts - timedelta(hours=23, minutes=59)
    assert makeup.after_parent_cancels(starts, late) == "forfeited"


@pytest.mark.parametrize(
    ("mark", "excuse_in_time", "expected"),
    [
        ("attended", None, "held"),
        ("not_excused", None, "held"),
        ("excused", None, "held"),  # the teacher's own choice, the time was used
        ("excused", True, "returned"),
        ("not_excused", False, "forfeited"),
        ("cancelled_teacher", None, "returned"),
        ("cancelled_school", None, "returned"),
        (None, None, "booked"),
    ],
)
def test_booking_follows_the_mark_of_its_lesson(mark, excuse_in_time, expected):
    assert makeup.state_for(mark, excuse_in_time) == expected


def test_money_back_only_for_cancelled_individual_lessons_never_made_up():
    originals = [
        missed("cancelled_teacher", "a"),
        missed("cancelled_school", "b"),
        missed("excused", "c"),
        missed("cancelled_teacher", "d"),
        missed("cancelled_teacher", "e"),
        missed("cancelled_teacher", "f", individual=False),
        missed("cancelled_teacher", "g", kind="makeup"),
        missed("cancelled_teacher", "h"),
    ]
    bookings = [
        booking("held", original="d"),
        booking("returned", original="e"),
        booking("forfeited", original="h"),
    ]
    assert [m.id for m in makeup.never_made_up(originals, bookings)] == ["a", "b", "e"]
