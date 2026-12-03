import pytest
from sqlalchemy import select

from app.db.models import shared
from common import testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def invoiced(client, db):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    return shop, family, shop.invoices(family)[0]


def state(shop, family):
    return shop.invoices(family)[0]["state"]


def to_sort(client):
    return client.get("/statement-rows", headers=testing.headers("office")).json()


def test_only_the_right_symbol_and_amount_pay_and_a_reload_counts_nothing_twice(client, db):
    shop, family, invoice = invoiced(client, db)
    symbol = invoice["variable_symbol"]
    wrong = ["7800;CZK;;A;x", f"7000;CZK;{symbol};B;x", f"7800;EUR;{symbol};C;x"]
    assert shop.statement(*wrong)["to_sort"] == 3
    assert state(shop, family) == "issued"
    assert shop.statement(*wrong) == {"matched": 0, "to_sort": 0, "known": 3, "outgoing_ignored": 0}
    good = f"7800.00;CZK;00{symbol};D;x"
    assert shop.statement(*wrong, good)["matched"] == 1
    assert state(shop, family) == "paid"
    with db.transaction() as session:
        assert "payment" in set(session.scalars(select(shared.audit.c.what)))
    assert shop.statement(good)["known"] == 1
    assert {r["reason"] for r in to_sort(client)} == {"no_symbol", "wrong_amount", "wrong_currency"}


def test_two_identical_payments_in_one_file_are_two(client, db):
    shop, _, invoice = invoiced(client, db)
    row = f"7800;CZK;{invoice['variable_symbol']};A;x"
    assert shop.statement(row, row) == {
        "matched": 1,
        "to_sort": 1,
        "known": 0,
        "outgoing_ignored": 0,
    }
    assert to_sort(client)[0]["reason"] == "already_paid"


def test_an_unreadable_file_is_refused_whole(client, db):
    shop, family, invoice = invoiced(client, db)
    content = (
        "date;amount;currency;variable_symbol;account_name;message\n"
        f"2026-01-01;7800;CZK;{invoice['variable_symbol']};a;b\nbroken\n"
    )
    answer = client.post(
        "/statements",
        files={"file": ("x.csv", content.encode(), "text/csv")},
        headers=testing.headers("office"),
    )
    assert answer.json() == {"code": "unreadable_file", "details": {"line": "3"}}
    assert state(shop, family) == "issued"


def test_parts_assigned_by_hand_pay_once_they_reach_the_amount(client, db):
    shop, family, invoice = invoiced(client, db)
    office = testing.headers("office")
    shop.statement("3000;CZK;;A;x", "5000;CZK;;B;x", "10;CZK;;C;x")
    first, second, third = sorted(to_sort(client), key=lambda r: r["account_name"])
    assign = {"action": "assign", "invoice_number": invoice["number"]}
    assert client.post(
        f"/statement-rows/{first['id']}/resolve", json=assign, headers=office
    ).is_success
    assert state(shop, family) == "issued"
    client.post(f"/statement-rows/{second['id']}/resolve", json=assign, headers=office)
    assert state(shop, family) == "paid"
    assert client.get(f"/families/{family}/credit", headers=office).json()["balance"] == 200
    url = f"/statement-rows/{third['id']}/resolve"
    assert client.post(url, json={"action": "dismiss"}, headers=office).status_code == 400
    done = client.post(url, json={"action": "dismiss", "note": "omyl"}, headers=office)
    assert done.json()["state"] == "resolved" and to_sort(client) == []


def pay_by_card(client, family, invoice, action):
    parent = testing.headers("parent", family_id=family)
    started = client.post(f"/invoices/{invoice['id']}/card-payments", headers=parent).json()
    ref = started["redirect_url"].rsplit("/", 1)[1]
    page = client.get(f"/test-card/{ref}", headers=parent)
    assert "ZKUŠEBNÍ PLATBA" in page.text and "<input" not in page.text
    # The provider's page posts a plain form: no custom header.
    plain = {k: v for k, v in parent.items() if k != "X-Requested-With"}
    client.post(f"/test-card/{ref}/{action}", headers=plain, follow_redirects=False)
    return client.get(f"/card-payments/{started['id']}", headers=parent).json()["state"]


def test_card_fail_or_cancel_leaves_unpaid_then_card_and_bank_both_arrive(client, db):
    shop, family, invoice = invoiced(client, db)
    assert pay_by_card(client, family, invoice, "fail") == "failed"
    assert shop.invoices(family)[0]["card_failed_at"]
    assert pay_by_card(client, family, invoice, "cancel") == "cancelled"
    assert state(shop, family) == "issued"
    assert pay_by_card(client, family, invoice, "pay") == "succeeded"
    assert state(shop, family) == "paid"
    assert shop.statement(f"7800;CZK;{invoice['variable_symbol']};A;x")["to_sort"] == 1


def test_another_family_sees_nothing(client, db):
    _, _, invoice = invoiced(client, db)
    other = testing.headers("parent", family_id="00000000-0000-0000-0000-000000000001")
    assert client.get("/invoices", headers=other).json() == []
    assert client.get(f"/invoices/{invoice['id']}/document", headers=other).status_code == 404
    assert client.post(f"/invoices/{invoice['id']}/card-payments", headers=other).status_code == 404
