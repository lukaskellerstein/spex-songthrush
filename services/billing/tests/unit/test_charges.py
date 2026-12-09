"""Money rules (research R8) and the spec's US6 amounts."""

from datetime import date

import pytest

from app.domain.charges import Charge, Rule, discounted, lines, money_back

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


OLD = Rule(10)  # term 1: 10 % on courses
NEW = Rule(15, covers_rent=True)  # term 2 and later: 15 % on courses and rent


def amounts(charges, rule=OLD, renting=None) -> dict:
    return {line.enrolment: line.amount for line in lines(charges, rule, renting)}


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
    assert money_back(7800, n=20, lessons=1, percent=10) == 351
    assert money_back(7800, n=19, lessons=1, percent=0) == 410


def test_an_enrolment_with_nothing_due_is_not_ranked():
    gone = charge("a", 7800, due_nothing=True)
    assert amounts([gone, charge("b", 5400)]) == {"b": 5400}
    # Already corrected by a credit note: nothing more.
    assert amounts([gone, charge("b", 5400, invoiced=5400)]) == {}


# The new rule (spec 004, User Story 1).


def test_a_further_child_gets_fifteen_percent_off_the_course():
    assert amounts([charge("a", 7800), charge("b", 5400)], NEW) == {"a": 7800, "b": 4590}


def test_every_child_after_the_first_is_discounted_not_only_the_second():
    three = [charge("a", 7800), charge("b", 5400), charge("c", 3000)]
    assert amounts(three, NEW) == {"a": 7800, "b": 4590, "c": 2550}


def test_a_part_term_is_discounted_then_rounded_down_once():
    # 7 800 x 13 / 19 x 0.85 = 4 536.3
    found = amounts([charge("a", 9000), charge("b", 7800, n=19, k=13)], NEW)
    assert found == {"a": 9000, "b": 4536}


def test_a_child_with_two_courses_gets_both_discounted():
    two = [
        charge("big", 9000),
        charge("far", 5400, enrolment="p"),
        charge("far", 3000, enrolment="v"),
    ]
    assert amounts(two, NEW) == {"big": 9000, "p": 4590, "v": 2550}


def test_a_family_of_one_is_not_discounted():
    assert amounts([charge("a", 7800)], NEW) == {"a": 7800}


def test_a_tie_goes_to_the_eldest_under_the_new_rule_too():
    tie = [charge("young", 5000, born=2018), charge("old", 5000, born=2014)]
    assert amounts(tie, NEW) == {"old": 5000, "young": 4250}


def test_rent_does_not_count_in_the_ranking_total():
    # The younger child rents, which must not make it the first child.
    renting = {"b": date(2016, 1, 1)}
    assert discounted([charge("a", 7800), charge("b", 5400)], renting) == {"b"}


def test_a_child_who_only_rents_is_a_further_child_when_a_sibling_has_a_course():
    renting = {"r": date(2016, 1, 1)}
    assert discounted([charge("a", 7800)], renting) == {"r"}


def test_the_only_child_with_a_charge_is_the_first_child_even_if_it_only_rents():
    assert discounted([], {"r": date(2016, 1, 1)}) == set()


def test_a_sibling_joining_moves_the_discount_under_the_new_rule():
    before = charge("b", 5400, invoiced=5400)
    found = amounts([before, charge("a", 7800)], NEW)
    assert found == {"a": 7800, "b": -810}
    assert sum(found.values()) == 6990


def test_running_again_adds_nothing_under_the_new_rule():
    assert amounts([charge("a", 7800, invoiced=7800), charge("b", 5400, invoiced=4590)], NEW) == {}


def test_money_back_for_a_discounted_lesson_is_calculated_from_the_price_paid():
    assert money_back(7800, n=20, lessons=1, percent=15) == 331
    assert money_back(7800, n=20, lessons=1, percent=10) == 351


def test_the_line_says_which_percentage_was_taken_off():
    (first, second) = lines([charge("a", 7800), charge("b", 5400)], NEW)
    assert (first.percent, first.discounted) == (0, False)
    assert (second.percent, second.discounted) == (15, True)


def test_a_rule_of_zero_percent_discounts_nobody():
    assert amounts([charge("a", 7800), charge("b", 5400)], Rule(0)) == {"a": 7800, "b": 5400}
