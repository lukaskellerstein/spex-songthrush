"""Rent for one rental and one term (spec 004, FR-002, FR-003)."""

import pytest

from app.domain import charges, rentals
from app.domain.charges import Rule, rent_difference, rent_due

pytestmark = pytest.mark.unit

NEW = Rule(15, covers_rent=True)


def test_the_first_child_pays_the_whole_rent():
    assert rent_due(NEW, further=False) == 900


def test_a_further_child_gets_the_discount_on_rent_when_the_rule_covers_it():
    assert rent_due(NEW, further=True) == 765


def test_a_rule_that_does_not_cover_rent_leaves_it_alone():
    assert rent_due(Rule(10), further=True) == 900
    assert rent_due(Rule(15, covers_rent=False), further=True) == 900


def test_rent_stays_whole_crowns_for_every_percentage():
    # 900 is a multiple of 100, so the rounding down of FR-005 never has to cut anything.
    for percent in range(101):
        due = rent_due(Rule(percent, covers_rent=True), further=True)
        assert due == 9 * (100 - percent)


def test_the_deposit_is_a_constant_that_no_rule_touches():
    assert charges.DEPOSIT == 2000 == rentals.DEPOSIT
    assert not hasattr(charges, "deposit_due")


def test_the_difference_is_what_is_due_less_what_is_invoiced():
    assert rent_difference(765, 765) == 0
    assert rent_difference(765, 900) == -135  # became a further child
    assert rent_difference(900, 765) == 135  # became the first child
