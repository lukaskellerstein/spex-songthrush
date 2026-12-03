"""Audit findings 2, 7, 11, 14, 15, 21, 22, 23 and S1."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import cli
from app.jobs import jobs
from app.main import build_app
from songthrush_common import clock, testing
from songthrush_common.cli import run

from .conftest import TERM1, TERM2, Office, at, bank, ok, refused, uid
from .test_instruments import lines

YEAR = "2026/27"


def term_event(office, term_id, number, start, end, version=1):
    office.event(
        "school.term_changed",
        {
            "term_id": term_id,
            "year_name": YEAR,
            "number": number,
            "start": start,
            "end": end,
            "version": version,
        },
    )


def refund(office, family, enrolment=None, amount=410, number=1, **changes):
    extra = {"enrolment_id": enrolment} if enrolment else {}
    office.refund(family, number, amount, "2026-11-02", **extra, **changes)


def other_app(office, **changes):
    """The same database with other settings."""
    settings = office.app.state.settings.model_copy(update=changes)
    return Office(build_app(settings), office.db)


# --- 2: money back with no next invoice ---------------------------------------------------


def test_finding_2_money_back_says_whether_an_invoice_is_still_to_come(office):
    waiting = office.family(1)
    coming = office.family(2)
    office.enrol(waiting, 1)
    office.issued()
    office.enrol(coming, 2)  # not invoiced yet
    refund(office, waiting, number=1)
    refund(office, coming, number=2)
    rows = {row["family_id"]: row for row in ok(office.get("/credits"))}
    assert rows[waiting]["next_invoice"] is False
    assert rows[coming]["next_invoice"] is True
    # A term with something to charge again: the invoice will come.
    office.enrol(waiting, 1, term=TERM2)
    rows = {row["family_id"]: row for row in ok(office.get("/credits"))}
    assert rows[waiting]["next_invoice"] is True


def test_finding_2_a_skipped_family_still_has_an_invoice_to_come(office):
    family = office.family(1)
    office.enrol(family, 1, price=None)
    refund(office, family)
    assert ok(office.get("/credits"))[0]["next_invoice"] is True


# --- 7: cards off -------------------------------------------------------------------------


def test_finding_7_with_no_card_provider_nobody_pays_by_card(office):
    family = office.family(1)
    office.enrol(family, 1)
    invoice = office.issued()
    assert office.events("billing.invoice_issued")[0]["card"] is True
    assert ok(office.parent(family, "GET", f"/family/invoices/{invoice['id']}"))["card"] is True
    payment = ok(office.parent(family, "POST", f"/family/invoices/{invoice['id']}/pay"))["url"]
    payment_id = payment.rsplit("/", 1)[1]

    off = other_app(office, card_provider="none")
    document = ok(off.parent(family, "GET", f"/family/invoices/{invoice['id']}"))
    assert document["card"] is False
    refused(
        off.parent(family, "POST", f"/family/invoices/{invoice['id']}/pay"),
        409,
        "card_unavailable",
    )
    other = off.family(2)
    refused(
        off.parent(other, "POST", f"/family/invoices/{invoice['id']}/pay"),
        404,
        "invoice_not_found",
    )
    assert off.http.get(f"/fakecard/{payment_id}").status_code == 404
    posted = off.http.post(
        f"/fakecard/{payment_id}",
        json={"card_number": "4242424242424242"},
        headers=testing.CSRF_HEADERS,
    )
    assert posted.status_code == 404
    body = json.dumps({"payment_id": payment_id, "status": "succeeded", "amount": "7800.00"})
    assert off.http.post("/card/callback", content=body).status_code == 404
    row = ok(off.get(f"/invoices/{invoice['id']}"))
    assert (row["state"], row["paid"]) == ("unpaid", "0.00")

    clock.set_now(clock.now() + timedelta(days=22))
    off.job()
    assert off.events("billing.reminder_due")[0]["card"] is False
    off.app.state.db.dispose()


def test_finding_7_an_unknown_provider_stops_the_service(office):
    settings = office.app.state.settings.model_copy(update={"card_provider": "other"})
    with pytest.raises(RuntimeError):
        build_app(settings)


# --- 11: a rental recorded by mistake -----------------------------------------------------


def test_finding_11_a_rental_on_no_invoice_can_be_deleted(office):
    family = office.family(1)
    office.enrol(family, 1)
    instrument = office.instrument()
    rental = office.rent(instrument, 1)
    assert rental["deletable"] is True
    assert "deletable" not in ok(office.parent(family, "GET", "/family/rentals"))[0]
    gone = office.call("office", "DELETE", f"/rentals/{rental['id']}")
    assert gone.status_code == 204, gone.text
    assert ok(office.get("/rentals")) == []
    assert ok(office.get("/instruments"))[0]["state"] == "available"
    assert {line[0] for line in lines(office.preview()["families"][0])} == {"course"}
    refused(office.call("office", "DELETE", f"/rentals/{rental['id']}"), 404, "rental_not_found")


def test_finding_11_a_billed_rental_stays(office):
    family = office.family(1)
    office.enrol(family, 1)
    rental = office.rent(office.instrument(), 1)
    office.issued()
    assert ok(office.get("/rentals"))[0]["deletable"] is False
    refused(office.call("office", "DELETE", f"/rentals/{rental['id']}"), 409, "rental_billed")
    assert ok(office.get("/instruments"))[0]["state"] == "rented"


def test_finding_11_deleting_a_returned_rental_leaves_the_instrument_as_it_is(office):
    office.enrol(office.family(1), 1)
    rental = office.rent(office.instrument(), 1)
    office.take_back(rental, good=True, repair=True)
    assert office.call("office", "DELETE", f"/rentals/{rental['id']}").status_code == 204
    assert ok(office.get("/instruments"))[0]["state"] == "repair"


# --- 14: personal words of bank rows ------------------------------------------------------


def words(office):
    return {
        row["amount"]: (row["account_name"], row["message"], row["note"])
        for row in ok(office.get("/bank/rows"))
    }


def test_finding_14_old_rows_that_pay_nothing_lose_their_words(office):
    family = office.family(1)
    office.enrol(family, 1)
    office.issued()
    invoice = ok(office.get("/invoices"))[0]
    office.upload(bank(11), bank(22), bank(7800, invoice["variable_symbol"]))
    rows = {row["amount"]: row for row in ok(office.get("/bank/rows"))}
    ok(office.post(f"/bank/rows/{rows['22.00']['id']}/aside", {"note": "paní Nováková"}))
    clock.set_now(clock.now() + timedelta(days=364))
    office.job("forget-bank-words")
    assert words(office)["11.00"] == ("Novakova Jana", "x", None)
    office.upload(bank(33))
    clock.set_now(clock.now() + timedelta(days=2))
    office.job("forget-bank-words")
    assert words(office) == {
        "11.00": ("", "", None),
        "22.00": ("", "", None),
        "33.00": ("Novakova Jana", "x", None),
        "7800.00": ("Novakova Jana", "x", None),  # it pays a living family
    }
    # The rows stay and are still known in another upload.
    assert ok(office.upload(bank(11)))["known"] == 1


def test_finding_14_money_assigned_to_an_erased_familys_invoice_brings_no_words(office):
    family = office.family(1)
    office.enrol(family, 1)
    office.issued()
    invoice = ok(office.get("/invoices"))[0]
    office.upload(bank(7000), bank(800))
    rows = {row["amount"]: row for row in ok(office.get("/bank/rows"))}
    ok(office.assign(rows["7000.00"], invoice))
    office.event("school.family_erased", {"family_id": family})
    ok(office.assign(rows["800.00"], invoice))
    assert words(office)["800.00"] == ("", "", None)


def test_finding_14_a_row_paying_an_erased_family_is_blanked_by_the_job(office):
    family = office.family(1)
    office.enrol(family, 1)
    office.issued()
    invoice = ok(office.get("/invoices"))[0]
    office.upload(bank(7800, invoice["variable_symbol"]))
    office.event("school.family_erased", {"family_id": family})
    with office.db.engine.begin() as connection:  # as if it had been missed
        connection.exec_driver_sql("UPDATE bank_rows SET account_name = 'x', message = 'y'")
    office.job("forget-bank-words")
    assert words(office)["7800.00"] == ("", "", None)


def test_finding_14_the_job_runs_daily(office):
    job = next(j for j in jobs(office.app.state.settings) if j.name == "forget-bank-words")
    assert job.daily_at is not None


# --- 15: after a restore ------------------------------------------------------------------


def late_invoice(office):
    family = office.family(1)
    office.enrol(family, 1)
    invoice = office.issued()
    clock.set_now(clock.now() + timedelta(days=60))
    return family, invoice


def hold(office, capsys):
    assert run(office.app.state.settings, commands=cli.COMMANDS, argv=["hold-reminders"]) == 0
    assert "held" in capsys.readouterr().out


def test_finding_15_while_held_nobody_is_reminded_or_blocked(office, capsys):
    family, invoice = late_invoice(office)
    assert ok(office.get("/hold")) == {"since": None}
    hold(office, capsys)
    assert ok(office.get("/hold"))["since"]
    office.job()
    # An upload undone while held blocks nobody either.
    assert office.events("billing.reminder_due") == []
    assert office.events("billing.family_block_changed") == []

    refused_file = office.call("office", "POST", "/bank/files", content=b"nonsense")
    refused(refused_file, 422, "bank_file_invalid")
    assert ok(office.get("/hold"))["since"]

    assert ok(office.post("/hold/clear")) == {"since": None}
    office.job()
    assert len(office.events("billing.reminder_due")) == 1
    assert office.events("billing.family_block_changed")[0]["blocked"] is True


def test_finding_15_paying_unblocks_and_a_statement_lifts_the_hold(office, capsys):
    family, invoice = late_invoice(office)
    office.job()
    assert office.events("billing.family_block_changed")[-1]["blocked"] is True
    hold(office, capsys)
    ok(office.upload(bank(invoice["total"], invoice["variable_symbol"])))
    assert office.events("billing.family_block_changed")[-1]["blocked"] is False
    assert ok(office.get("/hold")) == {"since": None}


def test_finding_15_a_parent_cannot_lift_the_hold(office):
    family = office.family(1)
    assert office.parent(family, "POST", "/hold/clear").status_code == 403


# --- 21: a term nobody is enrolled in -----------------------------------------------------


def test_finding_21_a_term_without_enrolments_charges_the_rent(office):
    family = office.family(1)
    office.enrol(family, 1)
    office.rent(office.instrument(), 1)
    office.issued()
    refused(office.get("/invoices/preview", params={"term_id": TERM2}), 404, "term_not_found")
    term_event(office, TERM2, 2, "2027-02-01", "2027-06-30")
    term = next(t for t in ok(office.get("/terms")) if t["term_id"] == TERM2)
    assert (term["name_cs"], term["start"], term["issue_from"]) == (
        f"{YEAR}, 2. pololetí",
        "2027-02-01",
        "2027-01-18",
    )
    preview = ok(office.get("/invoices/preview", params={"term_id": TERM2}))
    assert [lines(f) for f in preview["families"]] == [[("rent", "Dítě 1", 900)]]
    issued = ok(office.post("/invoices/issue", {"term_id": TERM2}))["issued"]
    assert [(i["total"], i["term_name_cs"]) for i in issued] == [(900, f"{YEAR}, 2. pololetí")]


def test_finding_21_a_term_with_nothing_due_previews_empty(office):
    term_event(office, TERM2, 2, "2027-02-01", "2027-06-30")
    preview = ok(office.get("/invoices/preview", params={"term_id": TERM2}))
    assert (preview["families"], preview["skipped"]) == ([], [])
    assert ok(office.post("/invoices/issue", {"term_id": TERM2}))["issued"] == []


def test_finding_21_schools_term_wins_and_older_news_is_ignored(office):
    office.enrol(office.family(1), 1)
    term_event(office, TERM1, 1, "2026-09-02", "2027-01-29", version=2)
    term_event(office, TERM1, 1, "2026-08-01", "2027-01-01", version=1)
    terms = ok(office.get("/terms"))
    assert [(t["term_id"], t["start"], t["end"]) for t in terms] == [
        (TERM1, "2026-09-02", "2027-01-29")
    ]


# --- 22: money back after the price changed -----------------------------------------------


def test_finding_22_money_back_is_one_lesson_of_what_was_invoiced(office):
    family = office.family(1)
    enrolment = office.enrol(family, 1, price=7800, total=19)
    office.issued()
    office.change(enrolment, term_price=9500, lessons_total=20)
    refund(office, family, enrolment, amount=475)
    assert ok(office.get("/credits"))[0]["amount"] == 7800 // 19


def test_finding_22_not_invoiced_takes_the_amount_school_says(office):
    family = office.family(1)
    enrolment = office.enrol(family, 1)
    refund(office, family, enrolment, amount=475)
    refund(office, family, number=2, amount=300)  # an event from before it named it
    assert sorted(row["amount"] for row in ok(office.get("/credits"))) == [300, 475]


# --- 23: ended before the invoice ---------------------------------------------------------


def test_finding_23_lessons_had_before_the_end_are_invoiced(office):
    family = office.family(1)
    enrolment = office.enrol(family, 1)
    office.change(enrolment, status="ended", end_date="2026-10-06", lessons_billable=5)
    invoice = office.issued()
    line = invoice["lines"][0]
    assert (line["amount"], line["lessons_billable"], line["lessons_total"]) == (2052, 5, 19)
    assert office.preview()["families"] == []


def test_finding_23_ended_before_the_first_lesson_or_without_a_date_gives_no_line(office):
    family = office.family(1)
    early = office.enrol(family, 1, price=None)
    office.change(early, status="ended", end_date="2026-09-01", lessons_billable=0)
    undated = office.enrol(family, 2)
    office.change(undated, status="ended")
    preview = office.preview()
    assert (preview["families"], preview["skipped"]) == ([], [])


# --- S1: the school's details -------------------------------------------------------------


def test_s1_the_schools_details_stay_on_the_invoice_as_issued(office):
    set_up = other_app(
        office, school_address="Školní 1, Brno", school_company_id="12345678"
    )
    family = set_up.family(1)
    set_up.enrol(family, 1)
    invoice = set_up.issued()
    event = set_up.events("billing.invoice_issued")[0]
    assert (event["school_address"], event["school_company_id"]) == ("Školní 1, Brno", "12345678")
    # Read where nothing is set (any more): the invoice keeps what it was issued with.
    kept = ok(office.get(f"/invoices/{invoice['id']}"))
    assert (kept["school_address"], kept["school_company_id"]) == ("Školní 1, Brno", "12345678")
    set_up.app.state.db.dispose()


def test_s1_unset_details_are_not_said(office):
    office.enrol(office.family(1), 1)
    invoice = office.issued()
    assert (invoice["school_address"], invoice["school_company_id"]) == ("", "")
    assert not {"school_address", "school_company_id"} & set(
        office.events("billing.invoice_issued")[0]
    )
