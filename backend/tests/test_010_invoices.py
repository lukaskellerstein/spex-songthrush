"""Spec 010 Invoices."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import select
from test_004_timetable import TUESDAY, at
from test_005_messages import emails
from test_008_attendance import Term, mark

from songthrush.billing import numbering
from songthrush.billing.sample import load as load_prices
from songthrush.school.models import Lesson

PRICE_45 = 7800
ENSEMBLE = 2400


class Billing(Term):
    def __init__(self, world, monkeypatch, prices=True):
        super().__init__(world, monkeypatch)
        if prices:
            with world.db("billing") as db:
                load_prices(db)
            # The sample prices are of 2026/27; the tests' school year is 2030/31.
            self.set_prices(
                {"individual-30": 5400, "individual-45": PRICE_45, "ensemble": ENSEMBLE}
            )
        self.now_is("2030-08-20T10:00")

    def now_is(self, moment):
        super().now_is(moment)
        self.office = at(self.world, "billing", self.world.login("reditel@example.com"))

    def set_prices(self, prices):
        client = at(self.world, "billing", self.world.login("reditel@example.com"))
        response = client.put("/api/billing/prices/2030", json={"prices": prices})
        assert response.status_code == 200, response.text

    def arrive(self):
        self.world.deliver("billing", source="school")

    def send(self, term=1):
        response = self.api.post("/api/school/term-invoices", json={"year": 2030, "term": term})
        assert response.status_code == 200, response.text
        self.arrive()
        return response.json()

    def invoices(self, student=None):
        self.arrive()
        found = self.office.get("/api/billing/invoices").json()
        found.sort(key=lambda i: i["number"])
        if student is None:
            return found
        return [i for i in found if any(x["student_id"] == student for x in i["lines"])]

    def parent(self, email="novak@example.com"):
        return at(self.world, "billing", self.sign_in_parent(email))

    def jobs(self):
        app = self.world.app("school")
        for job in app.state.jobs:
            with app.state.sessions.begin() as db:
                job(db)
        self.arrive()


@pytest.fixture
def billing(world, monkeypatch):
    return Billing(world, monkeypatch)


def lines(invoice, kind=None):
    return [
        (x["kind"], x["student_id"], x["amount"])
        for x in invoice["lines"]
        if kind is None or x["kind"] == kind
    ]


def pdf_text(content):
    """The text of our PDFs: their streams are not compressed."""
    assert content.startswith(b"%PDF-")
    cmap = {
        int(code, 16): chr(int(char, 16))
        for code, char in re.findall(rb"<([0-9A-F]{2})> <([0-9A-F]{4})>", content)
    }
    return "\n".join(
        "".join(cmap[b] for b in bytes.fromhex(found.decode()))
        for found in re.findall(rb"<([0-9A-F]+)> Tj", content)
    )


def test_a1_numbers_have_no_gaps_also_at_once_and_the_first_can_be_set(billing):
    world = billing.world
    url = "/api/billing/numbering"
    assert billing.office.put(url, json={"year": 2030, "first": 41}).status_code == 200

    def take(_):
        with world.db("billing") as db:
            return numbering.take(db, 2030)

    with ThreadPoolExecutor(8) as pool:
        taken = list(pool.map(take, range(20)))
    assert sorted(taken) == [f"2030-{n:04d}" for n in range(41, 61)]

    with pytest.raises(RuntimeError), world.db("billing") as db:
        assert numbering.take(db, 2030) == "2030-0061"
        raise RuntimeError("the invoice could not be made")

    billing.solo()
    billing.planned([billing.cyril], start="16:00")
    billing.send()
    assert [i["number"] for i in billing.invoices()] == ["2030-0061", "2030-0062"]
    late = billing.office.put(url, json={"year": 2030, "first": 1})
    assert (late.status_code, late.json()["detail"]) == (409, "numbering_started")
    with world.db("billing") as db:
        assert numbering.take(db, 2031) == "2031-0001"


def test_a2_the_highest_child_pays_full_price_every_other_child_a_tenth_less(billing):
    billing.solo()
    billing.ensemble()  # Cyril and Dana
    billing.planned([billing.ben], group_id=billing.group, room_id=billing.far, start="17:30")
    billing.send()

    [novak] = billing.invoices(billing.anna)
    assert lines(novak) == [
        ("course", billing.anna, PRICE_45),
        ("course", billing.ben, ENSEMBLE),
        ("discount", billing.ben, -240),
    ]
    assert novak["total"] == PRICE_45 + ENSEMBLE - 240
    # Equal totals: one of the two still pays full price.
    [smith] = billing.invoices(billing.cyril)
    assert smith["total"] == 2 * ENSEMBLE - 240
    assert all(x["kind"] in ("course", "discount") for i in billing.invoices() for x in i["lines"])


def test_a3_a_later_start_pays_for_the_lessons_left_rounded_down(billing):
    full = billing.solo()
    late = billing.planned(
        [{"student_id": billing.cyril, "starts_on": "2030-11-04"}], start="16:00"
    )
    total = len(billing.dates(full))
    left = len(billing.dates(late))
    assert 0 < left < total
    billing.send()

    [smith] = billing.invoices(billing.cyril)
    assert smith["total"] == PRICE_45 * left // total
    [line] = smith["lines"]
    assert (line["lessons_charged"], line["lessons_total"]) == (left, total)
    [novak] = billing.invoices(billing.anna)
    assert novak["total"] == PRICE_45  # one child, the whole term: no discount

    # Added after the last Monday of the term: no lesson is left, so nothing to pay.
    billing.now_is("2031-01-28T10:00")
    billing.planned([{"student_id": billing.ben, "starts_on": "2031-01-28"}], start="17:00")
    assert billing.invoices(billing.ben) == []


def test_a4_one_button_sends_one_invoice_to_each_family_due_in_14_days(billing):
    billing.solo()
    billing.ensemble()
    billing.now_is("2030-08-18T10:00")  # 15 days before the term
    early = billing.api.post("/api/school/term-invoices", json={"year": 2030, "term": 1})
    assert (early.status_code, early.json()["detail"]) == (422, "too_early")
    billing.now_is("2030-08-19T10:00")
    assert billing.invoices() == []
    billing.world.deliver("messages", source="billing")

    assert billing.send() == {"families": 2}
    billing.send()  # pressed twice

    made = billing.invoices()
    assert sorted(i["family"] for i in made) == ["Rodič novak", "Rodič smith"]
    assert {(i["issued_on"], i["due_on"], i["kind"]) for i in made} == {
        ("2030-08-19", "2030-09-02", "term")
    }
    billing.world.deliver("messages", source="billing")
    invoice_mail = [m for m in emails(billing.world) if "2030-00" in m["Subject"]]
    assert sorted(m["To"] for m in invoice_mail) == ["novak@example.com", "smith@example.com"]
    [listed] = [t for t in billing.api.get("/api/school/term-invoices").json() if t["term"] == 1]
    assert listed["sent_on"] == "2030-08-19"


def test_a4_without_a_price_the_invoice_waits_until_the_director_sets_it(world, monkeypatch):
    billing = Billing(world, monkeypatch, prices=False)
    billing.solo()
    billing.send()
    assert billing.invoices() == []
    assert billing.office.get("/api/billing/waiting-for-price").json() == [
        {"year": 2030, "item": "individual-45", "families": 1}
    ]
    billing.set_prices({"individual-45": PRICE_45})
    assert [i["total"] for i in billing.invoices()] == [PRICE_45]


def test_a5_a_later_charge_makes_a_further_invoice_and_a_sent_one_never_changes(billing):
    billing.solo()
    billing.send()
    [first] = billing.invoices()

    billing.set_prices({"individual-45": 9000})
    billing.planned([billing.ben], start="16:00")  # a sibling joins
    billing.planned([billing.cyril], start="17:00")  # a family with no invoice yet

    made = billing.invoices()
    assert made[0] == first
    [further] = billing.invoices(billing.ben)
    # Anna's total (7800) is below Ben's (9000): only new charges are affected.
    assert (further["kind"], further["total"]) == ("further", 9000)
    assert [i["total"] for i in billing.invoices(billing.cyril)] == [9000]

    billing.ensemble(weekday=TUESDAY)
    billing.planned(
        [billing.anna], group_id=billing.group, room_id=billing.far, weekday=TUESDAY, start="18:00"
    )
    assert billing.invoices()[0] == first


def test_a6_money_back_is_on_the_next_invoice_at_the_discounted_value(billing):
    billing.solo()
    sibling = billing.planned([billing.ben], start="16:00", length_minutes=30)
    group = billing.planned(
        [billing.cyril, billing.dana], group_id=billing.group, room_id=billing.far, start="17:00"
    )
    total = len(billing.dates(sibling))
    billing.send()
    [novak] = billing.invoices(billing.ben)
    assert ("discount", billing.ben, -540) in lines(novak)

    billing.now_is("2030-09-01T10:00")
    billing.cancel("2030-09-02", "2030-09-02")  # all three lessons
    with billing.world.db("school") as db:
        moved = db.scalar(
            select(Lesson).where(Lesson.weekly_id == group["id"], Lesson.date == date(2030, 9, 9))
        )
        moved.status = "cancelled_school"
        moved_id = moved.id
    response = billing.api.post(
        f"/api/school/lessons/{moved_id}/move",
        json={"date": "2030-09-10", "start": "17:00", "room_id": billing.far},
    )
    assert response.status_code == 200, response.text
    billing.now_is("2030-09-16T20:00")
    lesson = billing.lesson_on(sibling, "2030-09-16")
    assert mark(billing.teaching(), lesson, (billing.ben, "attended", "")).status_code == 200

    billing.now_is("2031-01-31T20:00")  # the term is not over
    billing.jobs()
    billing.now_is("2031-02-01T08:00")
    billing.jobs()
    assert len(billing.invoices()) == 2  # money back alone makes no invoice

    for weekly in (
        {"start": "15:00", "students": [billing.anna]},
        {"start": "16:00", "students": [billing.ben]},
    ):
        billing.planned(weekly["students"], term=2, start=weekly["start"])
    billing.planned([billing.cyril], term=2, start="17:00", weekday=TUESDAY)
    billing.send(term=2)

    [_, following] = billing.invoices(billing.ben)
    back = {
        (x["student_id"], x["date"]): x["amount"]
        for x in following["lines"]
        if x["kind"] == "money_back"
    }
    assert back == {
        (billing.anna, "2030-09-02"): -(PRICE_45 // total),
        (billing.ben, "2030-09-02"): -(5400 * 90 // (100 * total)),
    }
    [_, smith] = billing.invoices(billing.cyril)
    # The group lesson that was never moved, for both children; the moved one gives nothing.
    assert sorted(
        (x["student_id"], x["date"], x["amount"])
        for x in smith["lines"]
        if x["kind"] == "money_back"
    ) == [
        (billing.cyril, "2030-09-02", -(ENSEMBLE // total)),
        (billing.dana, "2030-09-02", -(ENSEMBLE * 90 // (100 * total))),
    ]

    # It appears on one invoice only.
    billing.planned([billing.dana], term=2, start="18:00")
    [*_, later] = billing.invoices(billing.dana)
    assert lines(later, "money_back") == []


def test_a7_a_parent_sees_own_invoices_and_downloads_them_as_pdf_without_vat(billing):
    billing.solo()
    billing.ensemble()
    billing.send()
    [mine] = billing.invoices(billing.anna)
    [theirs] = billing.invoices(billing.cyril)

    parent = billing.parent()
    [seen] = parent.get("/api/billing/my/invoices").json()
    assert seen == mine
    number = mine["number"]
    for language, title in (("cs", "Faktura"), ("en", "Invoice")):
        response = parent.get(f"/api/billing/my/invoices/{mine['id']}/pdf?lang={language}")
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/pdf"
        text = pdf_text(response.content)
        assert f"{title} {number}" in text
        assert number.replace("-", "") in text and mine["variable_symbol"] == number.replace(
            "-", ""
        )
        assert "Rodič novak" in text and "Housle" in text and "7800" in text
        assert "DPH" not in text and "VAT" not in text
    assert parent.get(f"/api/billing/my/invoices/{theirs['id']}/pdf").status_code == 404
    assert parent.get("/api/billing/invoices").status_code == 403


def test_a8_a_cancelled_invoice_keeps_its_number_and_a_new_one_is_issued(billing):
    billing.solo()
    billing.send()
    [wrong] = billing.invoices()

    response = billing.office.post(f"/api/billing/invoices/{wrong['id']}/cancel")
    assert response.status_code == 200, response.text
    cancelled, new = billing.invoices()
    assert (cancelled["number"], cancelled["state"]) == (wrong["number"], "cancelled")
    assert cancelled["lines"] == wrong["lines"]
    assert (new["number"], new["state"], new["kind"]) == ("2030-0002", "sent", "term")
    assert new["total"] == wrong["total"]
    again = billing.office.post(f"/api/billing/invoices/{wrong['id']}/cancel")
    assert (again.status_code, again.json()["detail"]) == (409, "already_cancelled")


def test_a9_a_student_who_stops_mid_term_gets_no_money_back(billing):
    violin = billing.solo()
    billing.send()
    [first] = billing.invoices()

    billing.now_is("2030-10-01T10:00")
    assert billing.api.delete(f"/api/school/timetable/{violin['id']}").status_code == 204
    billing.jobs()
    assert billing.invoices() == [first]

    # Coming back to the same course in the same term is not charged again.
    billing.planned([billing.anna], start="16:00")
    assert billing.invoices() == [first]
