"""The stock, renting, rent and deposit on invoices, returns and repaid deposits."""

import threading
import time

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.models import InvoiceLine, Rental

from .conftest import TERM1, TERM2, at, bank, ok, refused, uid


def lines(invoice):
    return [(line["kind"], line["student_name"], line["amount"]) for line in invoice["lines"]]


def rented(office, family_number: int = 1, child: int = 1, **instrument):
    """A family with one child on the violin who rents one for term 1."""
    family = office.family(family_number)
    office.enrol(family, child)
    violin = office.instrument(**instrument)
    return family, violin, office.rent(violin, child)


def pay(office, invoice):
    ok(office.upload(bank(invoice["total"], invoice["variable_symbol"])))


# --- the stock ---------------------------------------------------------------------------


def test_the_office_records_and_edits_instruments(office):
    violin = office.instrument()
    assert violin == {
        "id": violin["id"],
        "number": "V-01",
        "kind": "violin",
        "size": "3/4",
        "condition": "dobrý",
        "state": "available",
    }
    office.instrument("F-01", "flute", None)
    body = {"number": "V-01", "kind": "violin", "size": "4/4", "condition": "škrábanec"}
    changed = ok(office.call("office", "PUT", f"/instruments/{violin['id']}",
                             json={**body, "state": "repair"}))
    assert (changed["size"], changed["state"]) == ("4/4", "repair")
    # Without a state it stays.
    changed = ok(office.call("office", "PUT", f"/instruments/{violin['id']}", json=body))
    assert changed["state"] == "repair"
    assert sorted(office.stock()) == ["F-01", "V-01"]
    refused(
        office.post("/instruments", {"number": " V-01 ", "kind": "flute", "condition": "x"}),
        409,
        "instrument_number_taken",
    )
    refused(
        office.call("office", "PUT", f"/instruments/{violin['id']}",
                    json={**body, "number": "F-01"}),
        409,
        "instrument_number_taken",
    )
    refused(
        office.call("office", "PUT", f"/instruments/{uid(1)}", json=body),
        404,
        "instrument_not_found",
    )


@pytest.mark.parametrize(
    "body",
    [
        {"number": "V-1", "kind": "violin", "condition": "x"},
        {"number": "C-1", "kind": "cello", "size": "3/4", "condition": "x"},
        {"number": "V-1", "kind": "violin", "size": "2/4", "condition": "x"},
        {"number": "P-1", "kind": "piano", "condition": "x"},
        {"number": " ", "kind": "flute", "condition": "x"},
    ],
)
def test_only_violins_have_a_size(office, body):
    refused(office.post("/instruments", body), 422, "invalid_request")
    assert office.stock() == {}


# --- renting -----------------------------------------------------------------------------


def test_renting_and_what_refuses_it(office):
    family, violin, rental = rented(office)
    assert (rental["rented_on"], rental["student_name"], rental["family_name"]) == (
        "2026-08-18",
        "Dítě 1",
        "Rodina 1",
    )
    assert (rental["instrument_cs"], rental["term_name_cs"], rental["deposit"]) == (
        "Housle 3/4, č. V-01",
        "2026/27, 1. pololetí",
        "not_billed",
    )
    assert office.stock()["V-01"]["state"] == "rented"
    refused(office.try_rent(violin), 409, "instrument_rented")
    # Its state cannot be set while it is rented; the rest can.
    body = {"number": "V-01", "kind": "violin", "size": "3/4", "condition": "x"}
    path = f"/instruments/{violin['id']}"
    for state in ("available", "repair"):
        refused(
            office.call("office", "PUT", path, json={**body, "state": state}),
            409,
            "instrument_rented",
        )
    assert ok(office.call("office", "PUT", path, json=body))["state"] == "rented"

    broken = office.instrument("V-02")
    ok(office.call("office", "PUT", f"/instruments/{broken['id']}",
                   json={**body, "number": "V-02", "state": "repair"}))
    refused(office.try_rent(broken), 409, "instrument_in_repair")

    spare = office.instrument("V-03")
    refused(office.try_rent(spare, child=99), 409, "student_not_enrolled")
    refused(office.try_rent(spare, term=TERM2), 409, "student_not_enrolled")
    ended = office.enrol(family, 5, status="ended")
    refused(office.try_rent(spare, child=5), 409, "student_not_enrolled")
    other = office.family(2)
    office.enrol(other, 6)
    office.family(2, status="left")
    office.change(ended)
    refused(office.try_rent(spare, child=6), 409, "family_left")
    at("2027-02-01")
    refused(office.try_rent(spare), 409, "term_ended")
    at("2027-01-31")
    assert office.rent(spare)["student_name"] == "Dítě 1"


def test_who_may_rent_is_listed(office):
    family = office.family()
    office.enrol(family, 1)
    office.enrol(family, 1, "theory", 2900)
    office.enrol(family, 2, status="ended")
    office.enrol(office.family(2, status="left"), 3)
    office.enrol(family, 4, term=TERM2)
    listed = ok(office.get("/rentable"))
    assert [
        (t["term_id"], [(s["student_name"], s["family_name"]) for s in t["students"]])
        for t in listed
    ] == [(TERM1, [("Dítě 1", "Rodina 1")]), (TERM2, [("Dítě 4", "Rodina 1")])]
    at("2027-02-01")
    assert [t["term_id"] for t in ok(office.get("/rentable"))] == [TERM2]


def test_two_rentals_at_once_rent_it_once(office):
    family = office.family()
    office.enrol(family, 1)
    office.enrol(family, 2)
    violin = office.instrument()
    answers = []

    def rent(child):
        answers.append(office.try_rent(violin, child))

    threads = [threading.Thread(target=rent, args=(child,)) for child in (1, 2)]
    # Hold the money lock until both requests wait for it, so that they really overlap.
    with office.db.engine.connect() as holder:
        holder.execute(text("SELECT pg_advisory_lock(hashtextextended('billing:money', 0))"))
        for thread in threads:
            thread.start()
        waiting = text(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted "
            "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        )
        deadline = time.time() + 20
        while holder.scalar(waiting) < 2:
            assert time.time() < deadline, "the requests did not take the lock"
            time.sleep(0.05)
        holder.execute(text("SELECT pg_advisory_unlock(hashtextextended('billing:money', 0))"))
        holder.commit()
    for thread in threads:
        thread.join(timeout=30)
    assert sorted(a.status_code for a in answers) == [200, 409], [a.text for a in answers]
    assert next(a for a in answers if a.status_code == 409).json()["code"] == "instrument_rented"
    assert len(office.rentals()) == 1


def test_the_database_holds_the_rental_rules_too(office):
    _, violin, rental = rented(office)
    office.issued()
    with office.db.session() as session:
        first = session.scalars(select(Rental)).one()
        columns = {c.name: getattr(first, c.name) for c in Rental.__table__.columns}
    with pytest.raises(IntegrityError, match="uq_rentals_open_instrument"):
        with office.db.session() as session:
            session.add(Rental(**{**columns, "id": uid(1)}))
    for kind, constraint in (
        ("deposit", "uq_invoice_lines_deposit_rental"),
        ("rent", "uq_invoice_lines_rent_term"),
    ):
        with pytest.raises(IntegrityError, match=constraint):
            with office.db.session() as session:
                line = session.scalars(select(InvoiceLine).where(InvoiceLine.kind == kind)).one()
                copy = {c.name: getattr(line, c.name) for c in InvoiceLine.__table__.columns}
                session.add(InvoiceLine(**{**copy, "id": uid(2), "position": 50}))


# --- invoices ----------------------------------------------------------------------------


def test_the_first_invoice_holds_rent_and_deposit_without_discount(office):
    family = office.family()
    office.enrol(family, 1, "violin", 7800)
    office.enrol(family, 2, "piano", 5400)
    # The second child rents, whose courses are discounted.
    office.rent(office.instrument(), child=2)
    expected = [
        ("course", "Dítě 1", 7800),
        ("course", "Dítě 2", 5400),
        ("discount", "Dítě 2", -540),
        ("rent", "Dítě 2", 900),
        ("deposit", "Dítě 2", 2000),
    ]
    (planned,) = office.preview()["families"]
    assert (lines(planned), planned["total"]) == (expected, 15560)
    invoice = office.issued()
    assert (lines(invoice), invoice["total"]) == (expected, 15560)
    assert invoice["lines"][3]["course_name_cs"] == "Housle 3/4, č. V-01"
    assert invoice["lines"][4]["course_name_en"] == "Violin 3/4, no. V-01"
    shown = ok(office.parent(family, "GET", f"/family/invoices/{invoice['id']}"))
    assert shown == {**invoice, "card": True}
    (event,) = office.events("billing.invoice_issued")
    assert [(e["kind"], e["course_name"], e["amount"]) for e in event["lines"][3:]] == [
        ("rent", "Housle 3/4, č. V-01", 900),
        ("deposit", "Housle 3/4, č. V-01", 2000),
    ]
    # Nothing new: no invoice and no number.
    assert office.preview()["families"] == []
    assert office.issue() == []
    office.enrol(office.family(2), 3)
    assert office.issued()["number"] == "2026-0002"


def test_the_rent_does_not_choose_who_pays_in_full(office):
    family = office.family()
    office.enrol(family, 1, price=5400)
    office.enrol(family, 2, price=5000)
    office.rent(office.instrument(), child=2)  # 5000 + 900 + 2000 is more than 5400
    assert ("discount", "Dítě 2", -500) in lines(office.issued())


def test_a_rental_after_the_term_invoice_goes_on_a_further_one(office):
    family = office.family()
    office.enrol(family, 1)
    office.issued()
    office.rent(office.instrument())
    further = office.issued()
    assert lines(further) == [("rent", "Dítě 1", 900), ("deposit", "Dítě 1", 2000)]
    assert further["total"] == 2900
    assert office.issue() == []


def test_the_next_term_charges_rent_again_but_no_deposit(office):
    family, _, _ = rented(office)
    office.issued()
    office.enrol(family, 1, term=TERM2)
    assert lines(office.issued(TERM2)) == [("course", "Dítě 1", 7800), ("rent", "Dítě 1", 900)]
    assert office.issue(TERM2) == []


def test_a_rental_is_invoiced_without_an_enrolment_in_the_later_term(office):
    family, _, _ = rented(office)
    office.issued()
    office.enrol(office.family(2), 3, term=TERM2)
    new = [office.invoice(i["id"]) for i in office.issue(TERM2)]
    (mine,) = [i for i in new if i["family_id"] == family]
    assert (lines(mine), mine["term_name_cs"]) == (
        [("rent", "Dítě 1", 900)],
        "2026/27, 2. pololetí",
    )


def test_a_rental_of_an_unknown_family_is_skipped_and_listed(office):
    family = uid(1009)
    office.enrol(family, 1)
    office.rent(office.instrument())
    office.enrol(office.family(2), 3, term=TERM2)
    skipped = office.preview(TERM2)["skipped"]
    assert skipped == [
        {
            "family_id": family,
            "family_name": None,
            "student_names": ["Dítě 1"],
            "reason": "family_unknown",
        }
    ]
    assert [i["family_name"] for i in office.issue(TERM2)] == ["Rodina 2"]


def test_a_family_without_a_price_is_skipped_whole(office):
    family = office.family()
    office.enrol(family, 1, price=None)
    office.rent(office.instrument())
    assert office.issue() == []
    (skipped,) = office.preview()["skipped"]
    assert skipped["reason"] == "price_not_set"


def test_no_rent_for_a_term_that_began_after_the_return(office):
    family, _, rental = rented(office)
    # Back before its own term began: that term is still charged, once.
    ok(office.take_back(rental, good=False))
    assert lines(office.issued()) == [
        ("course", "Dítě 1", 7800),
        ("rent", "Dítě 1", 900),
        ("deposit", "Dítě 1", 2000),
    ]
    office.enrol(family, 1, term=TERM2)
    assert lines(office.issued(TERM2)) == [("course", "Dítě 1", 7800)]


def test_a_return_during_a_later_term_still_owes_that_term(office):
    family, _, rental = rented(office)
    office.issued()
    office.enrol(family, 1, term=TERM2, price=0)
    at("2027-03-01")
    ok(office.take_back(rental))
    assert lines(office.issued(TERM2)) == [("rent", "Dítě 1", 900)]


@pytest.mark.parametrize(("good", "deposit"), [(True, []), (False, [("deposit", "Dítě 1", 2000)])])
def test_the_deposit_of_a_rental_returned_before_any_invoice(office, good, deposit):
    _, _, rental = rented(office)
    state = ok(office.take_back(rental, good=good))["deposit"]
    assert state == ("not_charged" if good else "not_billed")
    assert lines(office.issued()) == [
        ("course", "Dítě 1", 7800),
        ("rent", "Dítě 1", 900),
        *deposit,
    ]


def test_money_back_comes_off_rent_and_deposit_too(office):
    family = office.family()
    office.enrol(family, 1, price=100)
    office.rent(office.instrument())
    office.refund(family, 1, 5000, "2026-06-01")
    invoice = office.issued()
    assert lines(invoice)[-1] == ("money_back", "Dítě 1", -3000)
    assert invoice["total"] == 0
    assert [c["remaining"] for c in ok(office.get("/credits"))] == [2000]


def test_the_director_changes_prices_for_later_lines_only(office):
    family, _, _ = rented(office)
    first = office.issued()
    assert ok(office.get("/rental-prices")) == {"rent": 900, "deposit": 2000}
    body = {"rent": 1000, "deposit": 2500}
    refused(office.call("office", "PUT", "/rental-prices", json=body), 403, "forbidden")
    assert ok(office.call("director", "PUT", "/rental-prices", json=body)) == body
    refused(
        office.call("director", "PUT", "/rental-prices", json={"rent": 0, "deposit": 1}),
        422,
        "invalid_request",
    )
    office.rent(office.instrument("V-02"))
    assert lines(office.issued()) == [("rent", "Dítě 1", 1000), ("deposit", "Dítě 1", 2500)]
    assert office.invoice(first["id"]) == first
    office.enrol(family, 1, term=TERM2)
    assert [line[2] for line in lines(office.issued(TERM2))] == [7800, 1000, 1000]


# --- returns and deposits ----------------------------------------------------------------


def test_returning_an_instrument(office):
    _, violin, rental = rented(office)
    at("2026-09-10")
    for day in ("2026-08-17", "2026-09-11"):
        refused(office.take_back(rental, returned_on=day), 422, "return_date_invalid")
    back = ok(office.take_back(rental, good=False, repair=True))
    assert (back["returned_on"], back["returned_good"], back["return_note"]) == (
        "2026-09-10",
        False,
        "po vrácení",
    )
    assert (office.stock()["V-01"]["state"], office.stock()["V-01"]["condition"]) == (
        "repair",
        "po vrácení",
    )
    refused(office.take_back(rental), 409, "rental_returned")
    refused(office.take_back({"id": uid(1)}), 404, "rental_not_found")
    refused(office.try_rent(violin), 409, "instrument_in_repair")
    # Another instrument, backdated and back in the stock; then it can be rented again.
    flute = office.instrument("F-01", "flute", None)
    other = office.rent(flute)
    at("2026-09-20")
    assert ok(office.take_back(other, returned_on="2026-09-15"))["returned_on"] == "2026-09-15"
    assert office.stock()["F-01"]["state"] == "available"
    office.rent(flute)


def repay(office, rental, note=None):
    return office.post(f"/rentals/{rental['id']}/deposit-repaid", {"note": note})


def test_a_good_return_lets_the_paid_deposit_be_repaid_once(office):
    family, _, rental = rented(office)
    refused(repay(office, rental), 409, "rental_not_returned")
    invoice = office.issued()
    ok(office.take_back(rental))
    refused(repay(office, rental), 409, "deposit_not_paid")
    assert office.rentals()[0]["deposit"] == "unpaid"
    pay(office, invoice)
    assert office.rentals()[0]["deposit"] == "to_repay"
    at("2026-09-05")
    done = ok(repay(office, rental, " na účet "))
    assert (done["deposit"], done["deposit_repaid_on"], done["deposit_repaid_note"]) == (
        "repaid",
        "2026-09-05",
        "na účet",
    )
    refused(repay(office, rental), 409, "deposit_repaid")
    refused(repay(office, {"id": uid(1)}), 404, "rental_not_found")
    (mine,) = ok(office.parent(family, "GET", "/family/rentals"))
    assert mine == {
        "id": rental["id"],
        "student_name": "Dítě 1",
        "instrument_cs": "Housle 3/4, č. V-01",
        "instrument_en": "Violin 3/4, no. V-01",
        "term_name_cs": "2026/27, 1. pololetí",
        "term_name_en": "2026/27, term 1",
        "rented_on": "2026-08-18",
        "returned_on": "2026-08-18",
        "returned_good": True,
        "deposit": "repaid",
        "deposit_repaid_on": "2026-09-05",
    }


def test_a_damaged_instrument_keeps_its_deposit(office):
    _, _, rental = rented(office)
    invoice = office.issued()
    pay(office, invoice)
    assert office.rentals()[0]["deposit"] == "paid"
    ok(office.take_back(rental, good=False))
    assert office.rentals()[0]["deposit"] == "kept"
    refused(repay(office, rental), 409, "deposit_not_returnable")


def test_a_deposit_never_charged_cannot_be_repaid(office):
    _, _, rental = rented(office)
    ok(office.take_back(rental))
    refused(repay(office, rental), 409, "deposit_not_paid")


def test_a_parent_sees_only_the_own_familys_rentals(office):
    family, _, rental = rented(office)
    other, _, theirs = rented(office, 2, 2, number="V-02")
    assert [r["id"] for r in ok(office.parent(family, "GET", "/family/rentals"))] == [rental["id"]]
    assert [r["id"] for r in ok(office.parent(other, "GET", "/family/rentals"))] == [theirs["id"]]
    assert ok(office.call("parent", "GET", "/family/rentals")) == []
