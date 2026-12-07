"""The course starts on Monday 12 July 2027; a week before it is Monday 5 July."""

import pytest
from sqlalchemy import delete, insert, select
from summer_setup import Summer

from billing import cards
from common.events import outbox


@pytest.fixture
def summer(world):
    return Summer(world).open()


@pytest.fixture
def refunds(monkeypatch):
    """Every refund the card provider is asked for."""
    asked: list[int] = []

    def refund(payment_id: str, amount: int) -> bool:
        asked.append(amount)
        return True

    monkeypatch.setattr(cards.provider, "refund", refund)
    return asked


def check(summer, moment="2027-07-06T00:01"):
    summer.world.at(moment)
    summer.world.jobs()
    return summer.office.get("/summer/courses")[0]


def mails(summer, child, subject):
    return [m for m in summer.world.mail(f"{child.lower()}@example.test") if subject in m]


def test_020_a1_fewer_than_six_are_cancelled_a_week_before(summer):
    for n in range(5):
        summer.book(f"Kid{n}")
    assert check(summer, "2027-07-05T23:59")["status"] == "open"
    assert check(summer)["status"] == "cancelled"
    assert summer.public() == []
    assert summer.hold("Late", expect=422) == {"detail": "course_closed"}


def test_020_a2_with_six_it_stays_and_is_not_cancelled_later(summer):
    ids = [summer.book(f"Kid{n}") for n in range(6)]
    assert check(summer)["status"] == "open"
    summer.office.post(f"/summer/bookings/{ids[0]}/cancel")
    assert check(summer, "2027-07-08T09:00")["status"] == "open"
    summer.book("Newcomer")


def test_020_a3_every_booking_is_refunded_once(summer, refunds):
    summer.book("Anna")
    summer.book("Ben")
    check(summer)
    check(summer, "2027-07-07T09:00")
    summer.world.bus.redeliver("billing")
    summer.world.flush()
    assert refunds == [3000, 3000]
    text = summer.world.client("billing", "office").get("/summer/payments.csv").text
    assert text.count(";refund;-3000;") == 2


def test_020_a4_a_payment_that_comes_too_late_is_refunded(summer, refunds):
    summer.world.at("2027-07-05T23:55")
    late = summer.hold("Late")["booking_id"]
    check(summer)
    summer.pay(late)
    assert refunds == [3000] and summer.bookings()[0]["status"] == "cancelled"
    assert len(mails(summer, "Late", "zrušen")) == 1


def test_020_a4_no_place_left_is_refunded(summer, refunds):
    for n in range(11):
        summer.book(f"Kid{n}")
    slow = summer.hold("Slow")["booking_id"]
    summer.pay(slow, flush=False)
    # The news of Slow's payment is delayed until someone else has taken the last place.
    sessions = summer.world.apps["billing"].state.sessions
    with sessions.begin() as session:
        waiting = session.execute(select(outbox).where(outbox.c.type == "summer.paid",
                                                       outbox.c.sent_at.is_(None))).one()
        session.execute(delete(outbox).where(outbox.c.seq == waiting.seq))
    summer.world.at("2027-05-03T10:16")
    summer.book("Quick")
    with sessions.begin() as session:
        session.execute(insert(outbox).values(
            id=waiting.id, type=waiting.type, payload=waiting.payload))
    summer.world.flush()
    states = {b["child"]: b["status"] for b in summer.bookings()}
    assert states["Slow Summer"] == "cancelled" and refunds == [3000]
    assert list(states.values()).count("paid") == 12
    assert len(mails(summer, "Slow", "plný")) == 1


def test_020_a5_one_email_that_names_the_course_and_the_money(summer):
    summer.book("Anna")
    summer.book("Ben", language="en")
    check(summer)
    check(summer, "2027-07-07T09:00")
    [czech] = mails(summer, "Anna", "zrušen")
    assert "12. 7. 2027" in czech and "3000 Kč" in czech
    [english] = mails(summer, "Ben", "cancelled")
    assert "12 July 2027" in english and "3000 CZK" in english


def test_020_a6_the_office_cancels_one_booking(summer, refunds):
    booking = summer.book("Anna")
    summer.world.client("school", "parent").post(f"/summer/bookings/{booking}/cancel", expect=403)
    summer.office.post(f"/summer/bookings/{booking}/cancel")
    summer.office.post(f"/summer/bookings/{booking}/cancel", expect=422)
    summer.world.flush()
    assert refunds == [3000] and summer.public()[0]["places_left"] == 12
    assert len(mails(summer, "Anna", "Zrušená rezervace")) == 1
    assert summer.parent("anna@example.test").get("/my/summer")[0]["status"] == "cancelled"
    summer.book("Anna")


def test_020_a7_a_failed_refund_is_on_the_to_pay_back_list(summer, monkeypatch):
    monkeypatch.setattr(cards.provider, "refund", lambda payment_id, amount: False)
    booking = summer.book("Anna")
    summer.office.post(f"/summer/bookings/{booking}/cancel")
    summer.world.flush()
    billing = summer.world.client("billing", "office")
    [item] = billing.get("/pay-backs")
    assert (item["amount"], item["family_name"], item["paid_on"]) == (3000, "Parent of Anna", None)
    assert ";refund;" not in billing.get("/summer/payments.csv").text
    billing.post(f"/pay-backs/{item['id']}/paid")
    assert ";refund;-3000;" in billing.get("/summer/payments.csv").text
