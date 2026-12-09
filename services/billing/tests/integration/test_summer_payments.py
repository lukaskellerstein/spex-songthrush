"""Paying for a summer place: once, by the provider's word, with no invoice."""

import uuid

import pytest
from sqlalchemy import func, select

from app.db.models import CreditEntry, FakeCard, Invoice, NumberCounter, Payment
from app.events import summer as events
from common import clock, testing
from tests.stall import Stall

pytestmark = pytest.mark.integration


@pytest.fixture
def stall(client, db, monkeypatch):
    return Stall(client, db, monkeypatch)


def test_a_successful_payment_is_told_once_and_makes_no_invoice(stall, db):
    _, headers = stall.parent()
    booking, started = stall.start(headers)
    stall.press(started, headers)
    stall.press(started, headers)
    stall.run()
    (told,) = stall.published("summer_paid")
    assert (told["booking_id"], told["amount"]) == (booking, 3000)
    stall.start(headers, booking, expect=409)
    with db.transaction() as session:
        for model in (Invoice, Payment, CreditEntry, NumberCounter):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_the_job_learns_of_a_payment_when_the_parent_does_not_come_back(stall, db):
    _, headers = stall.parent()
    _, started = stall.start(headers)
    with db.transaction() as session:
        card = session.get(FakeCard, started["redirect_url"].rsplit("/", 1)[1])
        card.state, card.paid_at = "succeeded", clock.now()
    assert stall.published("summer_paid") == []
    stall.run()
    stall.run()
    assert len(stall.published("summer_paid")) == 1


@pytest.mark.parametrize("action", ["fail", "cancel"])
def test_a_payment_that_fails_frees_the_place(stall, action):
    _, headers = stall.parent()
    booking, started = stall.start(headers)
    stall.press(started, headers, action)
    assert stall.published("summer_payment_failed")[0]["booking_id"] == booking
    assert stall.published("summer_paid") == []
    stall.start(headers, booking)  # the parent may try again


def test_a_lapsed_hold_takes_no_money(stall):
    _, headers = stall.parent()
    booking = str(uuid.uuid4())
    stall.lapsed.add(booking)
    assert stall.start(headers, booking, expect=409)[1]["code"] == "hold_lapsed"


def test_another_family_cannot_see_or_use_a_payment(stall, client):
    _, headers = stall.parent()
    _, started = stall.start(headers)
    _, other = stall.parent()
    ref = started["redirect_url"].removeprefix("/api/billing")
    assert client.get(ref, headers=other).status_code == 404
    assert client.post(f"{ref}/pay", headers=other).status_code == 404
    assert client.get(f"/summer/card-payments/{started['id']}", headers=other).status_code == 404
    assert "selže" in client.get(ref, headers=headers).text


def test_money_is_for_the_office_only(stall, client):
    _, _, _, headers = stall.paid()
    teacher = testing.headers("teacher", teacher_id=str(uuid.uuid4()))
    for path in (f"/summer/courses/{stall.course}/money", "/summer/attention"):
        assert client.get(path, headers=headers).status_code == 403
        assert client.get(path, headers=teacher).status_code == 403
    (line,) = stall.money()
    assert (line["amount"], line["child"], line["refund_state"]) == (3000, "Anička", None)


def test_the_school_confirming_the_place_is_remembered(stall, client):
    booking, payment, _, headers = stall.paid()
    stall.deliver(events.booked, "summer_booked", booking_id=booking, payment_id=payment)
    answer = client.get(f"/summer/card-payments/{payment}", headers=headers).json()
    assert (answer["state"], answer["confirmed"]) == ("succeeded", True)
