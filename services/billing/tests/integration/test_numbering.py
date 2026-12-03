import threading
from datetime import timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.db.models import shared
from app.domain import invoicing
from common import clock, testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def two_children(shop: Shop) -> tuple[str, str, str]:
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    shop.enrol(family, elder, shop.piano)
    shop.enrol(family, younger, shop.violin)
    return family, elder, younger


def test_one_invoice_per_family_with_the_sibling_discount(client, db):
    shop = Shop(client, db)
    family, _, _ = two_children(shop)
    assert shop.run() == [f"{clock.today().year}-0001"]
    assert shop.run() == []
    (invoice,) = shop.invoices(family)
    assert invoice["total"] == 7800 + 4860
    assert invoice["due_on"] == str(clock.today() + timedelta(days=14))
    (event,) = testing.published(db, shared, "invoice_issued")
    assert len(event["enrolment_ids"]) == 2
    page = client.get(
        f"/invoices/{invoice['id']}/document?lang=en", headers=testing.headers("office")
    )
    assert "Variable symbol" in page.text and invoice["variable_symbol"] in page.text
    assert "VAT" not in page.text and "DPH" not in page.text


def test_a_sibling_joining_later_gets_an_additional_invoice_with_the_difference(client, db):
    shop = Shop(client, db)
    family, (first, second) = shop.family("2016-01-01", "2014-01-01")
    shop.enrol(family, first, shop.violin)
    shop.run()
    shop.enrol(family, second, shop.piano)
    shop.run()
    assert [i["total"] for i in shop.invoices(family)] == [5400, 7260]


def test_numbers_have_no_gaps_after_an_interrupted_run_or_two_at_once(client, db, monkeypatch):
    shop = Shop(client, db)
    families = []
    for _ in range(4):
        family, (child,) = shop.family()
        shop.enrol(family, child, shop.piano)
        families.append(family)
    real, calls = invoicing.issue, []

    def failing(*args):
        calls.append(1)
        invoice = real(*args)
        if len(calls) == 2:
            raise RuntimeError("stopped half way")
        return invoice

    monkeypatch.setattr(invoicing, "issue", failing)
    with pytest.raises(RuntimeError):
        invoicing.run(db, shop.term, "office")
    monkeypatch.setattr(invoicing, "issue", real)
    threads = [
        threading.Thread(target=invoicing.run, args=(db, shop.term, "office")) for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    year = clock.today().year
    assert [i["number"] for i in shop.invoices()] == [f"{year}-000{n}" for n in range(1, 5)]


def test_a_new_year_starts_a_new_series(client, db, monkeypatch):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    real_today = clock.today()
    monkeypatch.setattr(clock, "today", lambda: real_today.replace(year=real_today.year + 1, day=1))
    other, (second,) = shop.family()
    shop.enrol(other, second, shop.violin)
    with db.transaction() as session:
        term = session.get(invoicing.TermCopy, shop.term)
        term.first_day = clock.today()
    with db.transaction() as session:
        term = session.get(invoicing.TermCopy, shop.term)
        assert invoicing.issue(session, term, other, "office").number.endswith("-0001")


def test_refused_before_the_confirm_by_date_has_passed(client, db):
    shop = Shop(client, db, confirm_by=clock.today())
    assert shop.run(expect=409)["code"] == "confirmation_still_open"


def test_refused_without_a_price(client, db):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, "00000000-0000-0000-0000-000000000009")
    assert shop.run(expect=409)["code"] == "price_missing"
    assert shop.invoices() == []


def test_a_sent_invoice_cannot_be_changed_or_deleted(client, db):
    shop = Shop(client, db)
    two_children(shop)
    shop.run()
    for statement in ("UPDATE invoice SET total = 1", "DELETE FROM invoice"):
        with pytest.raises(DBAPIError), db.transaction() as session:
            session.execute(text(statement))


def test_credit_notes_have_their_own_series_and_leaving_early_recharges_the_sibling(client, db):
    shop = Shop(client, db)
    family, (elder, younger) = shop.family("2014-01-01", "2016-01-01")
    gone = shop.enrol(family, elder, shop.piano)
    shop.enrol(family, younger, shop.violin)
    shop.run()
    (invoice,) = shop.invoices(family)
    url = f"/invoices/{invoice['id']}/credit-notes"
    office = testing.headers("office")
    body = {"enrolment_id": gone, "reason": "Odchod před první hodinou"}
    assert client.post(url, json=body, headers=office).json()["code"] == "lessons_already_taken"
    shop.enrol(family, elder, shop.piano, enrolment_id=gone, state="ended")
    made = client.post(url, json=body, headers=office).json()
    year = clock.today().year
    assert made == {"number": f"D{year}-0001", "additional_invoice": f"{year}-0002"}
    first, second = shop.invoices(family)
    assert first["total"] == 12660 and float(first["owed"]) == 4860
    assert second["total"] == 540  # the sibling now pays the full price
    assert shop.run() == []
    repay = client.post(
        f"/families/{family}/repayments", json={"amount": 1, "note": "hotově"}, headers=office
    )
    assert repay.json()["code"] == "amount_too_high"
    with db.transaction() as session:
        what = set(session.scalars(select(shared.audit.c.what)))
    assert {"invoice", "credit_note"} <= what


def test_money_back_is_credit_that_the_next_invoice_uses(client, db):
    from app.events import money_back

    shop = Shop(client, db)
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
    office = testing.headers("office")
    assert client.get(f"/families/{family}/credit", headers=office).json()["balance"] == 351
    assert client.get("/money-to-repay", headers=office).json()[0]["amount"] == 351
    shop.enrol(family, younger, shop.violin)
    shop.run()
    later = shop.invoices(family)[1]
    # The younger child's total is now the higher one, so the discount moves to the elder:
    # -900 for the elder, +780 for the younger's first course, 5400 for the new one.
    assert later["total"] == -900 + 780 + 5400 - 351
    assert later["lines"][-1] == {"kind": "credit_used", "amount": -351}
