import uuid
from datetime import timedelta

import pytest

from app.db.models import shared
from app.jobs import overdue
from common import clock, testing
from tests.integration.test_payments import pay_by_card
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_one_reminder_then_a_block_that_payment_lifts(client, db, monkeypatch):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    (invoice,) = shop.invoices(family)
    real = clock.now

    def on(days_after_due: int) -> int:
        monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=14 + days_after_due))
        with db.transaction() as session:
            return overdue.run(session)

    assert on(6) == 0
    assert on(7) == 1
    assert on(8) == 0
    assert len(testing.published(db, shared, "payment_reminder_due")) == 1
    assert testing.published(db, shared, "family_block_changed") == []
    on(30)
    on(31)
    (blocked,) = testing.published(db, shared, "family_block_changed")
    assert blocked == {"family_id": family, "blocked": True}
    office = testing.headers("office")
    assert [i["number"] for i in client.get("/unpaid", headers=office).json()] == [
        invoice["number"]
    ]
    shop.statement(f"7800;CZK;{invoice['variable_symbol']};A;x")
    changes = testing.published(db, shared, "family_block_changed")
    assert [c["blocked"] for c in changes] == [True, False]


class Overdue:
    """One family with one invoice, and a clock set by days after its due date."""

    def __init__(self, client, db, monkeypatch) -> None:
        self.client, self.db, self.monkeypatch = client, db, monkeypatch
        self.shop = Shop(client, db)
        self.family, (child, self.sibling) = self.shop.family("2015-01-01", "2017-01-01")
        self.shop.enrol(self.family, child, self.shop.piano)
        self.shop.run()
        (self.invoice,) = self.shop.invoices(self.family)
        self.real = clock.now

    def on(self, days_after_due: int) -> None:
        later = timedelta(days=14 + days_after_due)
        self.monkeypatch.setattr(clock, "now", lambda: self.real() + later)
        with self.db.transaction() as session:
            overdue.run(session)

    def unpaid(self, headers=None) -> list[dict]:
        answer = self.client.get("/unpaid", headers=headers or testing.headers("office"))
        assert answer.status_code == 200, answer.text
        return answer.json()

    def blocks(self) -> list[bool]:
        found = testing.published(self.db, shared, "family_block_changed")
        return [c["blocked"] for c in found]

    def assign(self, amount: int) -> None:
        """A payment without the symbol, given to the invoice by the office."""
        self.shop.statement(f"{amount};CZK;;Plátce;bez symbolu {amount}")
        office = testing.headers("office")
        (found,) = self.client.get("/statement-rows", headers=office).json()
        body = {"action": "assign", "invoice_number": self.invoice["number"]}
        answer = self.client.post(
            f"/statement-rows/{found['id']}/resolve", json=body, headers=office
        )
        assert answer.status_code == 200, answer.text


def test_the_thirtieth_day_is_the_first_one_that_blocks(client, db, monkeypatch):
    case = Overdue(client, db, monkeypatch)
    case.on(29)
    assert (case.unpaid(), case.blocks()) == ([], [])
    case.on(30)
    assert [i["number"] for i in case.unpaid()] == [case.invoice["number"]]
    assert case.blocks() == [True]


def test_a_part_payment_does_not_lift_the_block(client, db, monkeypatch):
    case = Overdue(client, db, monkeypatch)
    case.on(30)
    case.assign(800)
    assert [i["owed"] for i in case.unpaid()] == ["7000.00"]
    assert case.blocks() == [True]


def test_a_parent_reads_only_their_own_unpaid_invoices(client, db, monkeypatch):
    case = Overdue(client, db, monkeypatch)
    case.on(30)
    own = testing.headers("parent", family_id=case.family)
    other = testing.headers("parent", family_id=str(uuid.uuid4()))
    assert [i["number"] for i in case.unpaid(own)] == [case.invoice["number"]]
    assert case.unpaid(other) == []
    assert client.get("/unpaid", headers=testing.headers("teacher")).status_code == 403


def by_card(case: Overdue) -> None:
    assert pay_by_card(case.client, case.family, case.invoice, "pay") == "succeeded"


def by_hand(case: Overdue) -> None:
    case.assign(7800)


def by_credit_note(case: Overdue) -> None:
    answer = case.client.post(
        f"/invoices/{case.invoice['id']}/credit-notes",
        json={"amount": 7800, "reason": "Oprava"},
        headers=testing.headers("office"),
    )
    assert answer.status_code == 201, answer.text


@pytest.mark.parametrize("settle", [by_card, by_hand, by_credit_note])
def test_any_way_of_settling_lifts_the_block_at_once(client, db, monkeypatch, settle):
    case = Overdue(client, db, monkeypatch)
    case.on(30)
    settle(case)
    assert (case.unpaid(), case.blocks()) == ([], [True, False])


def test_the_block_stays_until_the_last_overdue_invoice_is_paid(client, db, monkeypatch):
    case = Overdue(client, db, monkeypatch)
    case.shop.enrol(case.family, case.sibling, case.shop.violin)
    case.shop.run()
    first, second = case.shop.invoices(case.family)
    case.on(30)
    case.shop.statement(f"{first['total']};CZK;{first['variable_symbol']};A;x")
    assert [i["number"] for i in case.unpaid()] == [second["number"]]
    assert case.blocks() == [True]
    case.shop.statement(f"{second['total']};CZK;{second['variable_symbol']};A;y")
    assert case.blocks() == [True, False]
