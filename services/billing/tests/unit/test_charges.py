"""Money rules (research R8) and the spec's US6 amounts."""

from datetime import date

import pytest

from app.domain.charges import Charge, lines, money_back

pytestmark = pytest.mark.unit


def charge(student, price, n=20, k=20, born=2015, enrolment=None, **more) -> Charge:
    return Charge(
        enrolment=enrolment or student,
        student=student,
        born=date(born, 1, 1),
        price=price,
        n=n,
        k=k,
        **more,
    )


def amounts(charges) -> dict:
    return {line.enrolment: line.amount for line in lines(charges)}


def test_the_highest_total_pays_full_and_the_others_ten_percent_less():
    assert amounts([charge("a", 7800), charge("b", 5400)]) == {"a": 7800, "b": 4860}


def test_a_later_start_is_charged_for_the_lessons_left_rounded_down():
    assert amounts([charge("a", 7800, n=19, k=13)]) == {"a": 5336}


def test_a_sibling_joining_moves_the_discount():
    before = charge("b", 5400, invoiced=5400)
    found = amounts([before, charge("a", 7800)])
    assert found == {"a": 7800, "b": -540}
    assert sum(found.values()) == 7260


def test_running_again_adds_nothing():
    assert amounts([charge("a", 7800, invoiced=7800), charge("b", 5400, invoiced=4860)]) == {}


def test_the_total_that_ranks_is_what_is_charged_for_the_term():
    # A dearer course joined late is a smaller total.
    joined_late = charge("late", 9000, n=20, k=5)
    assert amounts([joined_late, charge("a", 5400)]) == {"late": 2025, "a": 5400}


def test_a_tie_goes_to_the_eldest_and_a_child_ranks_by_all_courses():
    tie = [charge("young", 5000, born=2018), charge("old", 5000, born=2014)]
    assert amounts(tie) == {"old": 5000, "young": 4500}
    two = [
        charge("two", 3000, enrolment="p"),
        charge("two", 3000, enrolment="v"),
        charge("one", 5000),
    ]
    assert amounts(two) == {"p": 3000, "v": 3000, "one": 4500}


def test_money_back_is_the_value_actually_paid_per_lesson():
    assert money_back(7800, n=20, lessons=1, discounted=True) == 351
    assert money_back(7800, n=19, lessons=1, discounted=False) == 410


def test_an_enrolment_with_nothing_due_is_not_ranked():
    gone = charge("a", 7800, due_nothing=True)
    assert amounts([gone, charge("b", 5400)]) == {"b": 5400}
    # Already corrected by a credit note: nothing more.
    assert amounts([gone, charge("b", 5400, invoiced=5400)]) == {}
