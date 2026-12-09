"""Reading and setting the family discount of a term (spec 004, FR-012)."""

import uuid

import pytest
from sqlalchemy import select

from app.db.models import shared
from common import testing
from tests.shop import DIRECTOR, Shop

pytestmark = pytest.mark.integration

OFFICE = testing.headers("office")


def body(shop: Shop, number: int = 2, percent: int = 15, covers_rent: bool = True) -> dict:
    return {
        "school_year_id": shop.year,
        "term_number": number,
        "percent": percent,
        "covers_rent": covers_rent,
    }


def test_the_office_reads_every_rule_with_its_lock(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    (found,) = client.get("/family-discounts", headers=OFFICE).json()
    assert (found["term_number"], found["percent"], found["covers_rent"]) == (2, 15, True)
    assert found["locked"] is False
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    (found,) = client.get("/family-discounts", headers=OFFICE).json()
    assert found["locked"] is True


def test_only_the_director_may_set_it(client, db):
    shop = Shop(client, db, number=2)
    for role in ("office", "teacher", "parent"):
        who = testing.headers(
            role, **({"family_id": str(uuid.uuid4())} if role == "parent" else {})
        )
        assert client.put("/family-discounts", json=body(shop), headers=who).status_code == 403
    assert client.get("/family-discounts", headers=testing.headers("parent")).status_code == 403


def test_the_director_sets_a_term_that_is_not_invoiced_and_it_is_audited(client, db):
    shop = Shop(client, db, number=2, percent=10, covers_rent=False)
    answer = client.put("/family-discounts", json=body(shop, percent=20), headers=DIRECTOR)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["percent"], answer.json()["covers_rent"]) == (20, True)
    with db.transaction() as session:
        entry = session.execute(
            select(shared.audit).where(shared.audit.c.what == "family_discount")
        ).one()
    assert entry.before == {"percent": 10, "covers_rent": False}
    assert entry.after == {"percent": 20, "covers_rent": True}


def test_a_term_with_a_sent_invoice_cannot_be_changed(client, db):
    shop = Shop(client, db, number=2, percent=15, covers_rent=True)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    answer = client.put("/family-discounts", json=body(shop, percent=20), headers=DIRECTOR)
    assert (answer.status_code, answer.json()["code"]) == (409, "discount_term_invoiced")
    (found,) = client.get("/family-discounts", headers=OFFICE).json()
    assert found["percent"] == 15


def test_an_unknown_term_is_refused(client, db):
    shop = Shop(client, db, number=1)
    answer = client.put("/family-discounts", json=body(shop, number=2), headers=DIRECTOR)
    assert (answer.status_code, answer.json()["code"]) == (409, "unknown_term")


@pytest.mark.parametrize("change", [{"percent": 101}, {"percent": -1}, {"term_number": 3}])
def test_values_outside_the_limits_are_refused(client, db, change):
    shop = Shop(client, db, number=2)
    assert (
        client.put("/family-discounts", json=body(shop) | change, headers=DIRECTOR).status_code
        == 422
    )


def test_setting_a_missing_rule_makes_invoicing_possible(client, db):
    shop = Shop(client, db, number=2, rule=False)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    assert shop.run(expect=409)["code"] == "discount_rule_missing"
    assert client.put("/family-discounts", json=body(shop), headers=DIRECTOR).status_code == 200
    assert len(shop.run()) == 1
