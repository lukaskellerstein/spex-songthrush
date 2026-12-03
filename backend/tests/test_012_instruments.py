"""Spec 012 Instruments to rent."""

import pytest
from test_004_timetable import TUESDAY
from test_010_invoices import ENSEMBLE, PRICE_45, Billing, lines

RENT = 900
DEPOSIT = 2000


@pytest.fixture
def billing(world, monkeypatch):
    return Billing(world, monkeypatch)


def add(billing, number, **data):
    body = {"number": number, "instrument_id": billing.violin, "size": "3/4", "condition": "good"}
    response = billing.api.post("/api/school/rental-instruments", json={**body, **data})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def rent(billing, instrument, student, term=1):
    body = {"rental_instrument_id": instrument, "student_id": student, "year": 2030, "term": term}
    return billing.api.post("/api/school/rentals", json=body)


def rented(billing, instrument, student, term=1):
    response = rent(billing, instrument, student, term)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def give_back(billing, rental, condition="good", **data):
    url = f"/api/school/rentals/{rental}/return"
    return billing.api.post(url, json={"condition": condition, **data})


def refusal(response):
    return response.status_code, response.json()["detail"]


def instruments(billing):
    return {i["number"]: i for i in billing.api.get("/api/school/rental-instruments").json()}


def deposits(billing):
    billing.arrive()
    return billing.office.get("/api/billing/deposits").json()


def test_a1_each_instrument_has_its_own_number_kind_size_and_condition(billing):
    violin = add(billing, "V-1")
    found = instruments(billing)["V-1"]
    assert (found["kind"], found["size"], found["condition"]) == ("Housle", "3/4", "good")

    body = {"number": "V-1", "instrument_id": billing.violin, "size": "1/2", "condition": "good"}
    twice = billing.api.post("/api/school/rental-instruments", json=body)
    assert refusal(twice) == (409, "number_taken")

    changed = billing.api.put(
        f"/api/school/rental-instruments/{violin}",
        json={**body, "condition": "in_repair"},
    )
    assert changed.status_code == 200, changed.text
    found = instruments(billing)["V-1"]
    assert (found["size"], found["condition"]) == ("1/2", "in_repair")

    parent = billing.sign_in_parent("novak@example.com")
    assert parent.get("/api/school/rental-instruments").status_code == 403


def test_a2_a_rented_or_in_repair_instrument_is_refused(billing):
    broken = add(billing, "V-1", condition="in_repair")
    violin = add(billing, "V-2")
    assert refusal(rent(billing, broken, billing.anna)) == (409, "in_repair")
    rental = rented(billing, violin, billing.anna)
    assert refusal(rent(billing, violin, billing.ben)) == (409, "already_rented")
    assert refusal(rent(billing, violin, billing.ben, term=2)) == (409, "already_rented")
    [listed] = billing.api.get("/api/school/rentals").json()
    assert (listed["student"], listed["number"], listed["term"]) == ("novak 0", "V-2", 1)

    assert give_back(billing, rental).status_code == 200
    rented(billing, violin, billing.ben)
    billing.now_is("2031-02-01T10:00")
    other = add(billing, "V-3")
    assert refusal(rent(billing, other, billing.anna, term=1)) == (422, "term_over")


def test_a3_a_return_records_the_condition_and_lists_the_deposit_to_pay_back(billing):
    good = rented(billing, add(billing, "V-1"), billing.anna)
    bad = rented(billing, add(billing, "V-2"), billing.cyril)
    billing.send()
    assert deposits(billing) == []

    assert give_back(billing, good).status_code == 200
    for data in ({}, {"keep": 500}, {"reason": "crack"}, {"keep": 500, "reason": " "}):
        assert give_back(billing, bad, "damaged", **data).status_code == 422
    assert give_back(billing, bad, "damaged", keep=2001, reason="crack").status_code == 422
    assert give_back(billing, bad, "damaged", keep=500, reason="crack").status_code == 200
    assert refusal(give_back(billing, bad)) == (409, "already_returned")
    assert instruments(billing)["V-1"]["condition"] == "good"
    assert instruments(billing)["V-2"]["condition"] == "damaged"

    first, second = deposits(billing)
    assert (first["student"], first["amount"], first["keep"]) == ("novak 0", DEPOSIT, 0)
    assert (second["amount"], second["keep"], second["reason"]) == (1500, 500, "crack")
    [novak] = billing.invoices(billing.anna)
    assert (first["invoice"], first["invoice_paid"]) == (novak["number"], False)

    url = f"/api/billing/deposits/{good}/paid"
    assert billing.office.post(url).status_code == 204
    assert billing.office.post(url).status_code == 404
    assert [d["rental_id"] for d in deposits(billing)] == [bad]


def test_a3_a_return_is_listed_also_before_any_term_invoices_were_sent(billing):
    rental = rented(billing, add(billing, "V-1"), billing.anna)
    assert give_back(billing, rental).status_code == 200
    [item] = deposits(billing)
    assert (item["amount"], item["invoice"]) == (DEPOSIT, None)


def test_a4_rent_for_each_term_and_the_deposit_once_are_on_the_invoice(billing):
    billing.solo()  # Anna, and Ben with less: Ben gets the sibling discount
    billing.ensemble()
    billing.planned([billing.ben], group_id=billing.group, room_id=billing.far, start="17:30")
    anna = rented(billing, add(billing, "V-1"), billing.ben)
    billing.send()
    [novak] = billing.invoices(billing.anna)
    assert lines(novak) == [
        ("course", billing.anna, PRICE_45),
        ("course", billing.ben, ENSEMBLE),
        ("discount", billing.ben, -240),
        ("rent", billing.ben, RENT),
        ("deposit", billing.ben, DEPOSIT),
    ]

    # Mid-term: the full rent and the deposit on a further invoice, at once.
    billing.now_is("2030-11-05T10:00")
    rented(billing, add(billing, "V-2"), billing.anna)
    [_, further] = billing.invoices(billing.anna)
    assert further["kind"] == "further"
    assert lines(further) == [("rent", billing.anna, RENT), ("deposit", billing.anna, DEPOSIT)]

    # One is returned before the next term; the other goes on: rent, no second deposit.
    billing.now_is("2031-01-10T10:00")
    billing.planned([billing.dana], term=2, weekday=TUESDAY)
    assert give_back(billing, anna).status_code == 200
    billing.now_is("2031-02-01T08:00")
    billing.send(term=2)
    second = [i for i in billing.invoices(billing.anna) if i["term"] == 2]
    assert [lines(i) for i in second] == [[("rent", billing.anna, RENT)]]
    assert len(billing.invoices(billing.ben)) == 1
