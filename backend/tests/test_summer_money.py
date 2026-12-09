"""The card money of the summer course (billing) and its emails (messages)."""
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from st_billing import cards, main, models, summer
from st_common import clock, events
from st_common.db import Database
from st_messages import main as mail_main, models as mail_models, service

ASK = {"booking_id": "b1", "family_id": "f1", "family_name": "Rodina", "email": "f1@example.com", "amount": 3500,
       "expires": "2027-05-03T12:30:00"}


class Provider(cards.FakeCardProvider):
    def __init__(self):
        self.returned, self.down = [], False

    def refund(self, reference, amount):
        if self.down:
            raise ConnectionError("the provider does not answer")
        self.returned.append((reference, amount))


@pytest.fixture
def billing(pg_url, monkeypatch):
    clock.freeze(datetime(2027, 5, 3, 12))
    monkeypatch.setattr(cards, "provider", Provider())
    app = main.create(Database.fresh(pg_url("billing"), models.Base))
    yield app
    clock.freeze(None)


class Bus:
    def __init__(self, app):
        self.app, self.n = app, 0

    def __call__(self, type_, payload):
        self.n += 1
        events.dispatch(self.app.state.db, self.app.state.handlers, f"e{self.n}", type_, payload)

    def sent(self, type_):
        with self.app.state.db.session() as s:
            return [e.payload for e in s.scalars(select(events.Outbox).where(events.Outbox.type == type_))]


def pay(api, outcome="paid"):
    return api.post("/api/billing/public/fake-card/summer-b1", json={"outcome": outcome})


def test_a_visitor_pays_by_card_with_no_invoice(billing):
    bus, api = Bus(billing), TestClient(billing)
    assert api.post("/api/billing/public/summer/b1/card").status_code == 404  # billing has not heard of it yet
    bus("summer.checkout", ASK)
    assert api.post("/api/billing/public/summer/b1/card").json() == {"url": "/pay/fake/summer-b1"}
    assert api.get("/api/billing/public/fake-card/summer-b1").json() == {"amount": 3500, "status": "open"}
    assert pay(api, "declined").status_code == 200 and not bus.sent("summer.paid")
    assert pay(api).status_code == 200
    assert bus.sent("summer.paid") == [{"booking_id": "b1"}]
    assert pay(api).json()["code"] == "wrong_status"  # never charged twice
    bus("summer.checkout", ASK)  # a repeated request does not reopen a paid booking
    assert api.get("/api/billing/public/fake-card/summer-b1").json()["status"] == "paid"
    with billing.state.db.session() as s:
        assert not list(s.scalars(select(models.Invoice)))


def test_no_money_is_taken_after_the_held_time(billing):
    bus, api = Bus(billing), TestClient(billing)
    bus("summer.checkout", ASK)
    clock.freeze(datetime(2027, 5, 3, 12, 31))
    assert api.get("/api/billing/public/fake-card/summer-b1").json()["status"] == "expired"
    assert pay(api).json()["code"] == "too_late" and not bus.sent("summer.paid")


def test_the_money_goes_back_to_the_card_once(billing):
    bus, api = Bus(billing), TestClient(billing)
    bus("summer.checkout", ASK)
    pay(api)
    bus("summer.refund", {"booking_id": "b1", "reason": "cancelled"})
    bus("summer.refund", {"booking_id": "b1", "reason": "cancelled"})
    summer.send_refunds(billing.state.db)
    summer.send_refunds(billing.state.db)
    assert cards.provider.returned == [("summer-b1", 3500)]
    assert api.get("/api/billing/public/fake-card/summer-b1").json()["status"] == "refunded"
    parent = {"x-user-id": "p", "x-role": "parent", "x-family-id": "f1"}
    (kept,) = api.get("/api/billing/me/export", headers=parent).json()["card_payments"]
    assert (kept["amount"], kept["status"], kept["refunded_on"]) == (3500, "refunded", "2027-05-03")


def test_erasing_a_family_keeps_the_money_records_only(billing):
    bus, api = Bus(billing), TestClient(billing)
    bus("summer.checkout", ASK)
    bus("summer.checkout", {**ASK, "booking_id": "b2"})
    pay(api)
    bus("family.erased", {"id": "f1"})
    with billing.state.db.session() as s:
        assert [p.booking_id for p in s.scalars(select(models.SummerPayment))] == ["b1"]


def test_a_provider_that_does_not_answer_stops_nothing_and_is_asked_again(billing):
    bus, api = Bus(billing), TestClient(billing)
    bus("summer.checkout", ASK)
    pay(api)
    cards.provider.down = True
    bus("summer.refund", {"booking_id": "b1"})  # the event is handled all the same
    summer.send_refunds(billing.state.db)
    assert api.get("/api/billing/public/fake-card/summer-b1").json()["status"] == "returning"
    cards.provider.down = False
    summer.send_refunds(billing.state.db)
    assert cards.provider.returned == [("summer-b1", 3500)]


def test_money_the_provider_has_taken_is_never_dropped(billing):
    """A real provider reports a payment after it happened, however late."""
    bus = Bus(billing)
    bus("summer.checkout", ASK)
    clock.freeze(datetime(2027, 5, 3, 13))
    with billing.state.db.session() as s:
        summer.captured(s, "b1")
    assert bus.sent("summer.paid") == [{"booking_id": "b1"}]  # the school gives a place or returns it
    assert not cards.provider.returned
    with billing.state.db.session() as s:
        summer.captured(s, "b1")  # paid a second time
    assert cards.provider.returned == [("summer-b1", 3500)] and len(bus.sent("summer.paid")) == 1


def test_the_test_payment_page_does_not_exist_with_a_real_provider(billing, monkeypatch):
    bus, api = Bus(billing), TestClient(billing)
    bus("summer.checkout", ASK)
    monkeypatch.setattr(cards, "provider", object())
    assert pay(api).status_code == 404
    assert api.get("/api/billing/public/fake-card/summer-b1").status_code == 404


@pytest.mark.parametrize("language, booked, cancelled, full", [
    ("cs", "Letní kurz: místo je rezervované", "Letní kurz je zrušen", "Letní kurz je už plný"),
    ("en", "Summer course: the place is booked", "The summer course is cancelled", "The summer course is full"),
])
def test_emails_for_booking_and_cancelling_always_go(pg_url, tmp_path, monkeypatch, language, booked, cancelled, full):
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path))
    app = mail_main.create(Database.fresh(pg_url("messages"), mail_models.Base))
    bus = Bus(app)
    bus("family.saved", {"id": "f1", "name": "R", "email": "f1@example.com", "phone": "1", "language": language})
    with app.state.db.session() as s:
        service.set_preferences(s, "f1", {c: False for c in service.CHOICES})
    values = {"booking_id": "b1", "family_id": "f1", "student_name": "Ela", "date": "2027-07-12",
              "last": "2027-07-16", "total": 3500}
    day = {"cs": ("12. 7. 2027", "16. 7. 2027"), "en": ("12 July 2027", "16 July 2027")}[language]
    for subject, type_, extra in [(booked, "summer.booked", {}), (cancelled, "summer.refund", {"reason": "cancelled"}),
                                  (full, "summer.refund", {"reason": "full"})]:
        bus(type_, {**values, **extra})
        service.deliver(app.state.db)
        (path,) = (tmp_path / "email").glob("*")
        text = path.read_text()
        assert subject in text and "Ela" in text and "3 500 CZK" in text and day[0] in text
        if type_ == "summer.booked":
            assert day[1] in text and "9:00" in text
        path.unlink()
