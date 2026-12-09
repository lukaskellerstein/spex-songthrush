"""Money goes back once, and what does not go back is shown (user story 3)."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, text

from app.db.models import FakeCard, SummerPayment, SummerRefund, shared
from app.domain import journal
from app.events import privacy
from app.events import summer as events
from common import clock, testing
from tests.stall import Stall, at

pytestmark = pytest.mark.integration


@pytest.fixture
def stall(client, db, monkeypatch):
    return Stall(client, db, monkeypatch)


def office():
    return testing.headers("office")


def test_a_refund_goes_once_however_often_it_is_asked(stall, db):
    booking, payment, _, _ = stall.paid()
    stall.refund_due(payment)
    stall.refund_due(payment, "given_up")
    stall.run()
    stall.run()
    (told,) = stall.published("summer_refunded")
    assert (told["booking_id"], told["reason"]) == (booking, "course_cancelled")
    with db.transaction() as session:
        (refund,) = session.scalars(select(SummerRefund))
        assert (refund.state, refund.attempts) == ("done", 1)
        (card,) = session.scalars(select(FakeCard))
        assert card.refunded_key == payment


def test_a_provider_that_does_not_answer_is_asked_again(stall, client, db, monkeypatch):
    _, payment, _, _ = stall.paid()
    stall.refund_due(payment)
    cards = client.app.state.cards
    real = cards.refund

    def silent(*args):
        raise TimeoutError

    monkeypatch.setattr(cards, "refund", silent)
    stall.run()
    assert stall.money()[0]["refund_state"] == "due"
    monkeypatch.setattr(cards, "refund", real)
    stall.run()
    assert stall.money()[0]["refund_state"] == "done"


@pytest.mark.parametrize("then", ["retry", "by-hand"])
def test_a_failed_refund_stays_in_front_of_the_office(stall, client, then):
    _, payment, _, _ = stall.paid("pay-refund-fails")
    stall.refund_due(payment)
    stall.run()
    stall.run()
    (line,) = stall.attention()["failed_refunds"]
    assert (line["amount"], line["email"]) == (3000, "rodic@example.test")
    path = f"/summer/refunds/{line['refund_id']}/{then}"
    body = {"note": "hotově"} if then == "by-hand" else None
    assert client.post(path, json=body, headers=office()).status_code == 200
    stall.run()
    assert stall.attention()["failed_refunds"] == []
    assert stall.money()[0]["refund_state"] == ("done" if then == "retry" else "by_hand")
    assert len(stall.published("summer_refunded")) == 1


def test_money_with_no_place_is_shown_after_a_quarter_of_an_hour(stall, client, monkeypatch):
    _, payment, _, _ = stall.paid()
    assert stall.attention()["paid_without_place"] == []
    at(monkeypatch, clock.now() + timedelta(minutes=16))
    (line,) = stall.attention()["paid_without_place"]
    assert line["payment_id"] == payment
    assert client.post(f"/summer/payments/{payment}/refund", headers=office()).is_success
    stall.run()
    assert stall.attention()["paid_without_place"] == []


def test_a_payment_with_a_place_is_not_refunded_by_hand(stall, client):
    booking, payment, _, _ = stall.paid()
    stall.deliver(events.booked, "summer_booked", booking_id=booking, payment_id=payment)
    answer = client.post(f"/summer/payments/{payment}/refund", headers=office())
    assert answer.json()["code"] == "payment_has_a_place"


def test_the_school_hears_what_was_paid_by_a_time(stall, db, client):
    _, first, _, _ = stall.paid()
    _, second, _, _ = stall.paid()
    stall.refund_due(second, "given_up")
    _, headers = stall.parent()
    _, started = stall.start(headers)
    with db.transaction() as session:  # paid, and nobody has asked the provider yet
        card = session.get(FakeCard, started["redirect_url"].rsplit("/", 1)[1])
        card.state, card.paid_at = "succeeded", clock.now()
    ask = events.paid_before_replier(db, client.app.state.cards)
    answer = ask({"course_id": stall.course, "at": clock.now().isoformat()})
    assert [p["payment_id"] for p in answer["payments"]] == [first, started["id"]]
    earlier = (clock.now() - timedelta(hours=1)).isoformat()
    assert ask({"course_id": stall.course, "at": earlier})["payments"] == []


def test_a_refund_still_to_go_keeps_the_family_from_being_erased(stall, db):
    _, payment, family, _ = stall.paid("pay-refund-fails")
    balance = privacy.balance_replier(db)
    assert balance({"family_id": family})["credit"] == 0
    stall.refund_due(payment)
    assert balance({"family_id": family})["credit"] == 3000


def test_erasure_leaves_names_and_amounts_only(stall, db):
    _, payment, family, _ = stall.paid()
    with db.transaction() as session:
        assert privacy.export(session, uuid.UUID(family))["summer_payments"][0]["amount"] == 3000
    testing.deliver(db, shared, privacy.family_erased, "family_erased", {"family_id": family})
    with db.transaction() as session:
        kept = session.get(SummerPayment, uuid.UUID(payment)).snapshot
    assert kept["child"] == "Anička"
    assert not {"email", "phone", "birth_date"} & set(kept)


def test_unsuccessful_payments_go_after_a_month(stall, db, monkeypatch):
    _, headers = stall.parent()
    _, started = stall.start(headers)
    stall.press(started, headers, "fail")
    stall.paid()
    at(monkeypatch, clock.now() + timedelta(days=31))
    with db.transaction() as session:
        privacy.purge(session)
    with db.transaction() as session:
        assert [p.state for p in session.scalars(select(SummerPayment))] == ["succeeded"]


@pytest.mark.parametrize("refunded", [False, True])
def test_money_taken_and_returned_survives_a_restore(stall, db, refunded):
    _, payment, _, _ = stall.paid()
    if refunded:
        stall.refund_due(payment)
        stall.run()
    with db.transaction() as session:  # an older backup: none of it had happened
        session.execute(delete(SummerRefund))
        session.execute(delete(SummerPayment))
        session.execute(text("DELETE FROM fake_card"))
        session.execute(shared.outbox.delete())
    for expected in (1, 0):
        with db.transaction() as session:
            assert journal.apply(session)["summer"] == expected
    (line,) = stall.money()
    assert (line["amount"], line["refund_state"]) == (3000, "done" if refunded else None)
    assert len(stall.published("summer_refunded" if refunded else "summer_paid")) == 1
    # Nothing goes back a second time, and what had not gone back still can.
    stall.refund_due(payment)
    stall.run()
    assert stall.money()[0]["refund_state"] == "done"
    assert len(stall.published("summer_refunded")) == 1
