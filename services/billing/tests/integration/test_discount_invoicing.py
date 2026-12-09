"""The family discount on term invoices (spec 004): courses and rent, term by term.

Lines of one invoice come in no fixed order, so they are compared sorted."""

from datetime import timedelta

import pytest

from app.events import money_back
from common import clock, testing
from tests.integration.test_rentals import instrument, rent
from tests.shop import Shop
from tests.stall import at

pytestmark = pytest.mark.integration

OFFICE = testing.headers("office")


def amounts(invoice: dict) -> list[tuple[str, int]]:
    return sorted((x["kind"], x["amount"]) for x in invoice["lines"])


def frozen(invoice: dict) -> tuple:
    """What an invoice says, which must never change once it is sent."""
    return (invoice["number"], invoice["total"], invoice["lines"])


def expect(*lines: tuple[str, int]) -> list[tuple[str, int]]:
    return sorted(lines)


def two_children(shop: Shop):
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.piano)  # 7 800
    shop.enrol(family, younger, shop.violin)  # 5 400
    return family, elder, younger


def balance(client, family: str) -> int:
    return client.get(f"/families/{family}/credit", headers=OFFICE).json()["balance"]


# User Story 1


def test_a_further_child_pays_fifteen_percent_on_course_and_rent(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, elder, younger = two_children(shop)
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    (invoice,) = shop.invoices(family)
    assert amounts(invoice) == expect(
        ("course", 7800), ("course", 4590), ("rent", 765), ("deposit", 2000)
    )
    assert invoice["total"] == 13155 + 2000
    # Every line that can be discounted says what it was charged at; the deposit says nothing.
    assert sorted(x["percent"] for x in invoice["lines"] if "percent" in x) == [0, 15, 15]


def test_the_first_child_pays_full_rent_and_the_deposit_is_never_discounted(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, elder, younger = two_children(shop)
    assert rent(client, instrument(client), elder).status_code == 201
    shop.run()
    (invoice,) = shop.invoices(family)
    assert amounts(invoice) == expect(
        ("course", 7800), ("course", 4590), ("rent", 900), ("deposit", 2000)
    )


def test_three_children_all_after_the_first_are_discounted(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (a, b, c) = shop.family("2012-01-01", "2014-01-01", "2016-01-01")
    shop.enrol(family, a, shop.piano)
    shop.enrol(family, b, shop.violin)
    shop.enrol(family, c, shop.course("Teorie", 3000))
    shop.run()
    (invoice,) = shop.invoices(family)
    assert sorted(x["amount"] for x in invoice["lines"]) == [2550, 4590, 7800]


def test_a_child_who_only_rents_is_a_further_child_when_a_sibling_has_a_course(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.piano)
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    (invoice,) = shop.invoices(family)
    assert amounts(invoice) == expect(("course", 7800), ("rent", 765), ("deposit", 2000))


def test_the_only_child_with_a_charge_pays_full_rent_even_with_no_course(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (child,) = shop.family()
    assert rent(client, instrument(client), child).status_code == 201
    shop.run()
    assert amounts(shop.invoices(family)[0]) == expect(("rent", 900), ("deposit", 2000))


def test_a_rule_that_does_not_cover_rent_leaves_rent_at_full_price(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=False)
    family, elder, younger = two_children(shop)
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    assert amounts(shop.invoices(family)[0]) == expect(
        ("course", 7800), ("course", 4590), ("rent", 900), ("deposit", 2000)
    )


def test_the_invoice_document_says_fifteen_percent_in_both_languages(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, elder, younger = two_children(shop)
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    (invoice,) = shop.invoices(family)
    cs = client.get(f"/invoices/{invoice['id']}/document?lang=cs", headers=OFFICE).text
    en = client.get(f"/invoices/{invoice['id']}/document?lang=en", headers=OFFICE).text
    assert "sourozenecká sleva 15 %" in cs and "15 % sibling discount" in en
    assert "sleva 10 %" not in cs and "10 % sibling" not in en


# User Story 2


def test_a_term_without_a_rule_makes_no_invoice(client, db):
    shop = Shop(client, db, number=2, rule=False)
    family, elder, younger = two_children(shop)
    assert shop.run(expect=409)["code"] == "discount_rule_missing"
    assert shop.invoices(family) == []


def test_an_invoice_that_was_sent_does_not_change_when_the_family_changes(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, younger, shop.violin)
    shop.run()
    (sent,) = shop.invoices(family)
    assert amounts(sent) == expect(("course", 5400))
    # A sibling with a higher total joins: the younger child becomes a further child.
    shop.enrol(family, elder, shop.piano)
    shop.run()
    again, extra = shop.invoices(family)
    assert frozen(again) == frozen(sent)
    assert amounts(extra) == expect(("course", 7800), ("adjustment", -810))
    assert extra["total"] == 7800 - 810


def test_term_one_keeps_ten_percent_and_full_rent_while_term_two_has_the_new_rule(
    client, db, monkeypatch
):
    shop = Shop(client, db, number=1, percent=10, covers_rent=False)
    term_two = shop.add_term(2, 15, covers_rent=True)
    family, elder, younger = two_children(shop)
    shop.run()
    # A rental that starts late in term 1 is charged on an additional invoice of term 1.
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    first, extra = shop.invoices(family)
    assert amounts(first) == expect(("course", 7800), ("course", 4860))
    assert amounts(extra) == expect(("rent", 900), ("deposit", 2000))
    # Term 2 comes: its invoices are made in its own time, with its own rule.
    shop.enrol(family, elder, shop.piano, term_id=term_two)
    shop.enrol(family, younger, shop.violin, term_id=term_two)
    at(monkeypatch, clock.now() + timedelta(days=150))
    shop.run(term=term_two)
    second = shop.invoices(family)[-1]
    assert amounts(second) == expect(("course", 7800), ("course", 4590), ("rent", 765))
    # What was sent before is as it was.
    assert [frozen(i) for i in shop.invoices(family)[:2]] == [frozen(first), frozen(extra)]


def test_money_back_for_a_term_one_lesson_stays_at_ten_percent(client, db):
    shop = Shop(client, db, number=1, percent=10, covers_rent=False)
    shop.add_term(2, 15, covers_rent=True)  # the new rule exists; it must not reach term 1
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.course("Dražší", 9000))
    discounted = shop.enrol(family, younger, shop.piano)
    shop.run()
    shop.deliver(
        money_back.makeup_expired,
        "makeup_expired",
        term_id=shop.term,
        enrolment_id=discounted,
        family_id=family,
        lesson_ids=["x"],
    )
    assert balance(client, family) == 351  # 7 800 x 0.90 / 20


def test_money_back_for_a_term_two_lesson_is_calculated_from_the_fifteen_percent_price(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.course("Dražší", 9000))
    discounted = shop.enrol(family, younger, shop.piano)
    shop.run()
    shop.deliver(
        money_back.makeup_expired,
        "makeup_expired",
        term_id=shop.term,
        enrolment_id=discounted,
        family_id=family,
        lesson_ids=["x"],
    )
    assert balance(client, family) == 331  # 7 800 x 0.85 / 20 = 331.5, rounded down


# User Story 3


def test_a_sibling_with_a_higher_total_moves_the_discount_and_the_rent(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, younger, shop.violin)  # 5 400: the first child so far
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    (sent,) = shop.invoices(family)
    assert amounts(sent) == expect(("course", 5400), ("rent", 900), ("deposit", 2000))
    shop.enrol(family, elder, shop.piano)  # 7 800: now the first child
    shop.run()
    extra = shop.invoices(family)[1]
    assert amounts(extra) == expect(
        ("course", 7800), ("adjustment", -810), ("rent_adjustment", -135)
    )
    assert extra["total"] == 7800 - 810 - 135
    shop.run()
    assert len(shop.invoices(family)) == 2  # running again adds nothing


def test_a_further_child_who_starts_renting_later_is_charged_the_discounted_rent(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, elder, younger = two_children(shop)
    shop.run()
    assert rent(client, instrument(client), younger).status_code == 201
    shop.run()
    extra = shop.invoices(family)[1]
    assert amounts(extra) == expect(("rent", 765), ("deposit", 2000))
