"""Spec 011 Payments."""

import socket

import pytest
from test_005_messages import emails
from test_010_invoices import PRICE_45, Billing

HEADER = "date;amount;currency;variable_symbol;account_name;message"


@pytest.fixture
def billing(world, monkeypatch):
    return Billing(world, monkeypatch)


def row(amount, symbol, day="2030-08-25", currency="CZK", name="Novakova Jana"):
    return f"{day};{amount};{currency};{symbol};{name};Songthrush"


def load(billing, *rows):
    content = "\n".join([HEADER, *rows]) + "\n"
    response = billing.office.post("/api/billing/bank-statements", json={"content": content})
    assert response.status_code == 200, response.text
    return response.json()


def to_sort(billing):
    return billing.office.get("/api/billing/payments").json()


def states(billing):
    return {i["number"]: i["state"] for i in billing.invoices()}


def two_invoices(billing):
    billing.solo()
    billing.ensemble()
    billing.send()
    [mine] = billing.invoices(billing.anna)
    [theirs] = billing.invoices(billing.cyril)
    return mine, theirs


def tell(billing):
    """Carry billing's news to school and messages."""
    billing.world.deliver("school", "messages", source="billing")


def test_a1_the_right_symbol_and_full_amount_mark_the_invoice_paid(billing):
    mine, theirs = two_invoices(billing)
    found = load(billing, row(f"{mine['total']}.00", mine["variable_symbol"]))
    assert found == {"added": 1, "paid": 1, "to_sort": 0, "known": 0}
    assert states(billing) == {mine["number"]: "paid", theirs["number"]: "sent"}
    [paid] = billing.invoices(billing.anna)
    assert (paid["paid_on"], paid["owed"]) == ("2030-08-25", 0)
    assert to_sort(billing) == []
    cancel = billing.office.post(f"/api/billing/invoices/{mine['id']}/cancel")
    assert (cancel.status_code, cancel.json()["detail"]) == (409, "already_paid")

    for content in ("nonsense", f"{HEADER}\n2030-08-25;a lot;CZK;1;x;y\n"):
        bad = billing.office.post("/api/billing/bank-statements", json={"content": content})
        assert (bad.status_code, bad.json()["detail"]) == (422, "bad_file")
    parent = billing.parent()
    refused = parent.post("/api/billing/bank-statements", json={"content": HEADER})
    assert refused.status_code == 403


def test_a2_every_other_payment_is_on_a_list_that_the_office_sorts_by_hand(billing):
    mine, theirs = two_invoices(billing)
    total, symbol = mine["total"], mine["variable_symbol"]
    load(
        billing,
        row(f"{total}.00", ""),
        row(f"{total + 1}.00", symbol),
        row("100.00", symbol),
        row(f"{total}.00", symbol, currency="EUR"),
        row(f"{total}.00", "999"),
        row("-50.00", ""),
    )
    listed = to_sort(billing)
    assert len(listed) == 6
    assert set(states(billing).values()) == {"sent"}
    by = {(p["amount"], p["variable_symbol"], p["currency"]): p["id"] for p in listed}

    def assign(payment, *invoices):
        url = f"/api/billing/payments/{payment}/assign"
        return billing.office.post(url, json={"invoice_ids": [i["id"] for i in invoices]})

    assert assign(by[(total, symbol, "EUR")], mine).json()["detail"] == "wrong_currency"
    assert assign(by[(-50, "", "CZK")], mine).json()["detail"] == "not_incoming"
    assert assign(by[(100, symbol, "CZK")], mine, theirs).json()["detail"] == "too_little"

    # A part, then the rest.
    part = by[(100, symbol, "CZK")]
    assert assign(part, mine).status_code == 204
    [still] = billing.invoices(billing.anna)
    assert (still["state"], still["owed"]) == ("sent", total - 100)
    assert assign(part, mine).json()["detail"] == "already_sorted"
    assert assign(by[(total, "", "CZK")], mine).status_code == 204
    assert states(billing)[mine["number"]] == "paid"
    assert assign(by[(total + 1, symbol, "CZK")], mine).json()["detail"] == "nothing_to_pay"

    aside = by[(total, "999", "CZK")]
    assert billing.office.post(f"/api/billing/payments/{aside}/set-aside").status_code == 204
    assert len(to_sort(billing)) == 3


def test_a3_loading_the_same_file_twice_counts_nothing_twice(billing):
    mine, _ = two_invoices(billing)
    rows = [
        row(f"{mine['total']}.00", mine["variable_symbol"]),
        row("10.00", ""),
        row("10.00", ""),  # two equal payments in one file are two payments
    ]
    assert load(billing, *rows) == {"added": 3, "paid": 1, "to_sort": 2, "known": 0}
    before = (billing.invoices(), to_sort(billing))
    assert load(billing, *rows) == {"added": 0, "paid": 0, "to_sort": 0, "known": 3}
    assert (billing.invoices(), to_sort(billing)) == before


def test_a4_a_parent_pays_by_card_on_a_fake_offline_page(billing, monkeypatch):
    mine, theirs = two_invoices(billing)

    def offline(*args, **kwargs):
        raise AssertionError("an outside network call")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    parent = billing.parent()
    url = f"/api/billing/my/invoices/{mine['id']}/card"

    def start():
        response = parent.post(url, json={"language": "en"})
        assert response.status_code == 200, response.text
        return response.json()["url"]

    def choose(page, outcome):
        path = page.split("?")[0]
        return parent.post(f"{path}/{outcome}", follow_redirects=False)

    page = start()
    assert page.startswith("/api/billing/fake-card/")
    shown = parent.get(page)
    assert shown.status_code == 200 and "/success" in shown.text and "/failure" in shown.text

    failed = choose(page, "failure")
    assert (failed.status_code, failed.headers["location"]) == (303, "/my-invoices?card=failed")
    assert states(billing)[mine["number"]] == "sent" and to_sort(billing) == []
    assert choose(page, "success").status_code == 409  # a checkout is answered once

    paid = choose(start(), "success")
    assert paid.headers["location"] == "/my-invoices?card=paid"
    assert states(billing)[mine["number"]] == "paid" and to_sort(billing) == []
    assert parent.post(url, json={"language": "en"}).json()["detail"] == "nothing_to_pay"
    other = f"/api/billing/my/invoices/{theirs['id']}/card"
    assert parent.post(other, json={"language": "en"}).status_code == 404

    class Another:
        def checkout(self, reference, hellers, language):
            return f"https://cards.invalid/{reference}?amount={hellers}"

    billing.world.app("billing").state.cards = Another()
    smith = billing.parent("smith@example.com")
    answer = smith.post(other, json={"language": "cs"}).json()["url"]
    assert answer.endswith(f"?amount={theirs['total'] * 100}")


def test_a5_seven_days_after_the_due_date_the_family_gets_one_reminder(billing):
    mine, theirs = two_invoices(billing)  # due 2030-09-03
    load(billing, row(f"{theirs['total']}.00", theirs["variable_symbol"]))
    tell(billing)

    def reminders():
        tell(billing)
        return [
            m for m in emails(billing.world) if m["Subject"].startswith(("Upomínka", "Reminder"))
        ]

    def jobs(day):
        billing.now_is(f"{day}T10:00")
        app = billing.world.app("billing")
        for job in app.state.jobs:
            with app.state.sessions.begin() as db:
                job(db)

    jobs("2030-09-09")
    assert reminders() == []
    jobs("2030-09-10")
    jobs("2030-09-11")
    [mail] = reminders()
    assert mail["To"] == "novak@example.com" and mine["number"] in mail["Subject"]


def test_a6_after_30_days_the_invoice_is_unpaid_and_make_ups_cannot_be_booked(billing):
    violin = billing.solo()
    billing.send()  # due 2030-09-03
    [mine] = billing.invoices()
    billing.now_is("2030-09-01T10:00")
    billing.cancel("2030-10-07", "2030-10-14")
    missed = [billing.lesson_on(violin, day)["id"] for day in ("2030-10-07", "2030-10-14")]
    times = []
    for day in ("2030-10-15", "2030-10-22"):
        data = {"date": day, "start": "15:00", "length_minutes": 45, "room_id": billing.plain}
        offered = billing.teaching().post("/api/school/my/free-times", json=data)
        assert offered.status_code == 201, offered.text
        times.append(offered.json()["id"])

    def book(which):
        tell(billing)
        parent = billing.sign_in_parent("novak@example.com")
        data = {"student_id": billing.anna, "lesson_id": missed[which]}
        data["free_time_id"] = times[which]
        return parent.post("/api/school/my/makeups", json=data)

    def unpaid():
        return [i["number"] for i in billing.office.get("/api/billing/unpaid").json()]

    billing.now_is("2030-10-02T10:00")
    assert unpaid() == []
    assert book(0).status_code == 201

    billing.now_is("2030-10-03T10:00")
    assert unpaid() == [mine["number"]]
    refused = book(1)
    assert (refused.status_code, refused.json()["detail"]) == (409, "unpaid_invoice")

    load(billing, row(f"{mine['total']}.00", mine["variable_symbol"], day="2030-10-03"))
    assert unpaid() == []
    allowed = book(1)
    assert allowed.status_code == 201, allowed.text


def test_a7_money_back_with_no_next_invoice_is_listed_and_marked_paid_by_bank(billing):
    violin = billing.solo()  # novak goes on
    billing.planned([billing.cyril], start="16:00")  # smith does not
    total = len(billing.dates(violin))
    billing.send()
    billing.now_is("2030-09-01T10:00")
    billing.cancel("2030-09-02", "2030-09-02")

    def listed():
        billing.arrive()
        return billing.office.get("/api/billing/money-back").json()

    billing.now_is("2031-02-01T08:00")
    billing.jobs()
    assert listed() == []  # the next invoices are not out yet

    billing.planned([billing.anna], term=2)
    billing.send(term=2)
    [item] = listed()
    assert (item["family"], item["amount"]) == ("Rodič smith", PRICE_45 // total)
    url = f"/api/billing/money-back/{item['family_id']}/paid"
    changed = billing.office.post(url, json={"amount": item["amount"] + 1})
    assert (changed.status_code, changed.json()["detail"]) == (409, "amount_changed")
    assert billing.office.post(url, json={"amount": item["amount"]}).status_code == 204
    billing.jobs()
    assert listed() == []

    # What was paid by bank is not taken off a later invoice too.
    billing.planned([billing.cyril], term=2, start="16:00")
    [_, later] = billing.invoices(billing.cyril)
    assert [x["kind"] for x in later["lines"]] == ["course"]
