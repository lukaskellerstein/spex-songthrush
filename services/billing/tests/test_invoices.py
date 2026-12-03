"""Preview, issue, further invoices, numbering, immutability and money back."""

import threading
import time

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app import invoicing
from app.models import CreditUse, Invoice, InvoiceLine

from .conftest import TERM1, TERM2, at, ok, refused, uid


def lines(invoice):
    return [
        (line["kind"], line["student_name"], line["course_name_cs"], line["amount"])
        for line in invoice["lines"]
    ]


def count(office, model) -> int:
    with office.db.session() as session:
        return session.scalar(select(func.count()).select_from(model))


TWO_CHILDREN = [
    ("course", "Dítě 1", "Housle 45 min", 7800),
    ("course", "Dítě 1", "Hudební teorie 1", 2900),
    ("course", "Dítě 2", "Klavír 30 min", 5400),
    ("discount", "Dítě 2", "", -540),
]


def test_one_invoice_per_family_with_the_second_child_discounted(office):
    family = office.two_children()
    invoice = office.issued()
    assert lines(invoice) == TWO_CHILDREN
    assert invoice["total"] == 15560
    assert (invoice["number"], invoice["variable_symbol"]) == ("2026-0001", "20260001")
    assert (invoice["issued_on"], invoice["due_on"]) == ("2026-08-18", "2026-09-01")
    assert (invoice["family_name"], invoice["parent_name"], invoice["address"]) == (
        "Rodina 1",
        "Rodič 1",
        "Ulice 1, Brno",
    )
    assert (invoice["account_name"], invoice["account_number"]) == (
        "Songthrush",
        "1000000001/0100",
    )
    assert (invoice["state"], invoice["paid"], invoice["outstanding"]) == (
        "unpaid",
        "0.00",
        "15560.00",
    )
    assert (invoice["term_name_cs"], invoice["term_name_en"]) == (
        "2026/27, 1. pololetí",
        "2026/27, term 1",
    )
    first = invoice["lines"][0]
    assert (first["term_price"], first["lessons_total"], first["lessons_billable"]) == (
        7800,
        19,
        19,
    )
    assert [i["id"] for i in ok(office.parent(family, "GET", "/family/invoices"))] == [
        invoice["id"]
    ]
    shown = ok(office.parent(family, "GET", f"/family/invoices/{invoice['id']}"))
    assert shown == {**invoice, "card": True}
    assert "vat" not in str(invoice).lower() and "dph" not in str(invoice).lower()


def test_the_issued_event_is_in_the_familys_language(office):
    family = office.two_children("en")
    invoice = office.issued()
    (event,) = office.events("billing.invoice_issued")
    assert event == {
        "invoice_id": invoice["id"],
        "number": "2026-0001",
        "family_id": family,
        "total": 15560,
        "due_date": "2026-09-01",
        "variable_symbol": "20260001",
        "term_name": "2026/27, term 1",
        "account_name": "Songthrush",
        "account_number": "1000000001/0100",
        "card": True,
        "lines": [
            {"kind": kind, "student_name": name, "course_name": course, "lesson_date": None,
             "amount": amount}
            for kind, name, course, amount in [
                ("course", "Dítě 1", "Violin 45 min", 7800),
                ("course", "Dítě 1", "Music theory 1", 2900),
                ("course", "Dítě 2", "Piano 30 min", 5400),
                ("discount", "Dítě 2", "", -540),
            ]
        ],
    }
    assert invoice["language"] == "en"


def test_a_later_start_pays_the_lessons_left_and_then_the_discount(office):
    family = office.family()
    office.enrol(family, 1, "violin", 7800)
    office.enrol(family, 2, "piano", 5400, billable=7)
    invoice = office.issued()
    assert lines(invoice) == [
        ("course", "Dítě 1", "Housle 45 min", 7800),
        ("course", "Dítě 2", "Klavír 30 min", 1989),
        ("discount", "Dítě 2", "", -199),  # 1790 to pay
    ]
    assert invoice["total"] == 7800 + 1790


def test_a_tie_is_paid_in_full_by_the_lowest_student_id(office):
    family = office.family()
    office.enrol(family, 2, "violin", 7800)
    office.enrol(family, 1, "violin", 7800)
    assert lines(office.issued())[-1] == ("discount", "Dítě 2", "", -780)


def test_preview_writes_nothing_and_shows_what_issue_will_make(office):
    family = office.two_children()
    office.refund(family, 1, 390, "2026-09-07")
    unset = office.family(2)
    office.enrol(unset, 3, "violin", 7800)
    office.enrol(unset, 3, "theory", None)
    office.enrol(uid(5555), 4, "violin", 7800)  # no school.family_changed yet
    ended = office.family(3)
    office.enrol(ended, 5, "violin", 7800, status="ended")
    office.enrol(office.family(4), 6, "violin", 7800, billable=0)

    shown = office.preview()
    assert shown["term"] == {
        "term_id": TERM1,
        "year_name": "2026/27",
        "number": 1,
        "name_cs": "2026/27, 1. pololetí",
        "name_en": "2026/27, term 1",
        "start": "2026-09-01",
        "end": "2027-01-31",
        "issue_from": "2026-08-18",
    }
    assert [(f["family_id"], f["total"]) for f in shown["families"]] == [(family, 15560 - 390)]
    assert shown["skipped"] == [
        {
            "family_id": unset,
            "family_name": "Rodina 2",
            "student_names": ["Dítě 3"],
            "reason": "price_not_set",
        },
        {
            "family_id": uid(5555),
            "family_name": None,
            "student_names": ["Dítě 4"],
            "reason": "family_unknown",
        },
    ]
    for model in (Invoice, InvoiceLine, CreditUse):
        assert count(office, model) == 0
    assert office.events("billing.invoice_issued") == []

    answer = ok(office.post("/invoices/issue", {"term_id": TERM1}))
    assert answer["skipped"] == shown["skipped"]
    (new,) = answer["issued"]
    assert office.invoice(new["id"])["lines"] == shown["families"][0]["lines"]
    assert new["number"] == "2026-0001"


def test_terms_and_an_unknown_term(office):
    office.two_children()
    office.enrol(office.family(2), 3, term=TERM2)
    assert [(t["term_id"], t["issue_from"]) for t in ok(office.get("/terms"))] == [
        (TERM1, "2026-08-18"),
        (TERM2, "2027-01-18"),
    ]
    refused(office.post("/invoices/issue", {"term_id": uid(9)}), 404, "term_not_found")
    refused(office.get("/invoices/preview", params={"term_id": uid(9)}), 404, "term_not_found")


def test_events_from_before_the_new_fields_still_invoice(office):
    family = office.family(language="en")
    old = office.enrol(family, 1)
    for name in ("year_name", "term_number", "course_name_cs", "course_name_en"):
        del office.enrolments[old][name]
    with office.db.session() as session:
        session.execute(text("DELETE FROM enrolments"))
    office.change(old, course_name="Violin 45 min", term_name="2026/27, term 1")
    refund = office.refund(family, 1, 100, "2026-09-07")
    assert refund
    invoice = office.issued()
    assert (invoice["term_name_cs"], invoice["term_name_en"]) == (
        "2026/27, term 1",
        "2026/27, term 1",
    )
    assert invoice["lines"][0]["course_name_cs"] == "Violin 45 min"


def test_only_a_newer_version_changes_the_projections(office):
    family = office.family()
    enrolment = office.enrol(family, 1, price=7800)
    data = office.enrolments[enrolment]
    office.event("school.enrolment_changed", {**data, "term_price": 1, "version": 1})
    office.event("school.enrolment_changed", {**data, "term_price": 2, "version": 0})
    office.event(
        "school.family_changed",
        {"family_id": family, "name": "Old", "parent_name": "x", "email": "x", "phone": "x",
         "language": "en", "address": "", "status": "active", "version": 1},
    )
    invoice = office.issued()
    assert (invoice["total"], invoice["family_name"], invoice["language"]) == (7800, "Rodina 1", "cs")


def test_issuing_again_adds_nothing_and_uses_no_number(office):
    office.two_children()
    office.issued()
    assert office.issue() == []
    assert office.preview()["families"] == []
    assert len(office.events("billing.invoice_issued")) == 1
    office.enrol(office.family(2), 3)
    assert office.issued()["number"] == "2026-0002"


def test_numbers_go_by_family_id_and_start_again_each_year(office):
    second, first = office.family(2), office.family(1)
    office.enrol(second, 3)
    office.enrol(first, 4)
    assert [(i["number"], i["family_id"]) for i in office.issue()] == [
        ("2026-0001", first),
        ("2026-0002", second),
    ]
    at("2027-01-18")
    office.enrol(first, 4, term=TERM2)
    new = office.issued(TERM2)
    assert (new["number"], new["variable_symbol"]) == ("2027-0001", "20270001")
    assert [i["number"] for i in ok(office.get("/invoices"))] == [
        "2027-0001",
        "2026-0002",
        "2026-0001",
    ]


def test_a_failed_issue_leaves_nothing_and_no_gap(office, monkeypatch):
    office.enrol(office.family(1), 1)
    office.enrol(office.family(2), 2)
    publish, calls = invoicing._publish_issued, []

    def fail_second(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("boom")
        publish(*args)

    monkeypatch.setattr(invoicing, "_publish_issued", fail_second)
    with pytest.raises(RuntimeError):
        office.post("/invoices/issue", {"term_id": TERM1})
    assert count(office, Invoice) == count(office, InvoiceLine) == 0
    assert office.events("billing.invoice_issued") == []
    monkeypatch.undo()
    assert [i["number"] for i in office.issue()] == ["2026-0001", "2026-0002"]


@pytest.mark.parametrize("terms", [(TERM1, TERM1), (TERM1, TERM2)])
def test_concurrent_issues_make_no_duplicate_and_no_gap(office, terms):
    for number in range(1, 6):
        family = office.family(number)
        office.enrol(family, number * 10)
        office.enrol(family, number * 10, term=TERM2)
    answers = []

    def issue(term):
        answers.append(office.post("/invoices/issue", {"term_id": term}))

    threads = [threading.Thread(target=issue, args=(term,)) for term in terms]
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
    assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
    expected = 5 * len(set(terms))
    invoices = ok(office.get("/invoices"))
    assert sorted(i["number"] for i in invoices) == [
        f"2026-{n:04d}" for n in range(1, expected + 1)
    ]
    assert len({(i["family_id"], i["term_name_cs"]) for i in invoices}) == expected


def test_a_new_sibling_who_pays_in_full_moves_the_discount(office):
    family = office.two_children()
    office.issued()
    office.enrol(family, 3, "cello", 10200)
    office.enrol(family, 3, "ensemble", 2400)
    further = office.issued()
    assert lines(further) == [
        ("discount", "Dítě 1", "", -1070),  # was the full payer
        ("course", "Dítě 3", "Soubor 1", 2400),
        ("course", "Dítě 3", "Violoncello 60 min", 10200),
    ]
    assert further["total"] == 11530
    # Together exactly what the family should owe: 12600 + (7020 + 2610) + 4860.
    assert 15560 + further["total"] == 27090
    assert office.issue() == []


def test_a_new_course_that_overtakes_gives_back_a_discount(office):
    family = office.two_children()
    office.issued()
    office.enrol(family, 2, "cello", 10200, billable=19)
    further = office.issued()
    assert lines(further) == [
        ("discount", "Dítě 1", "", -1070),
        ("course", "Dítě 2", "Violoncello 60 min", 10200),
        ("discount", "Dítě 2", "", 540),
    ]
    assert further["total"] == 9670
    # And a third invoice counts the earlier changes: child 2 is still the full payer.
    office.enrol(family, 1, "ensemble", 2400)
    third = office.issued()
    assert lines(third) == [
        ("course", "Dítě 1", "Soubor 1", 2400),
        ("discount", "Dítě 1", "", -240),
    ]


def test_a_mid_term_start_after_the_term_invoice(office):
    family = office.two_children()
    office.issued()
    at("2026-11-02")
    office.enrol(family, 2, "ensemble", 2400, billable=7)  # floor(2400*7/19) = 884
    further = office.issued()
    assert lines(further) == [
        ("course", "Dítě 2", "Soubor 1", 884),
        ("discount", "Dítě 2", "", -89),
    ]


def test_what_was_invoiced_is_never_repriced_or_taken_back(office):
    family = office.family()
    first = office.enrol(family, 1, "violin", 7800)
    second = office.enrol(family, 2, "piano", 5400)
    never = office.enrol(office.family(2), 3, status="active", price=None)
    original = office.issued()
    office.change(first, term_price=9000, lessons_total=18, lessons_billable=18)
    office.change(second, status="ended", lessons_billable=3)
    office.change(never, term_price=7800, status="ended")
    assert office.issue() == []
    assert office.invoice(original["id"]) == original
    # The ended course still counts for who pays in full, at what was invoiced.
    office.enrol(family, 2, "theory", 2900)
    assert lines(office.issued()) == [
        # Child 2 now has 8300 against 7800 and pays in full; the 540 comes back.
        ("discount", "Dítě 1", "", -780),
        ("course", "Dítě 2", "Hudební teorie 1", 2900),
        ("discount", "Dítě 2", "", 540),
    ]


def test_invoices_and_lines_are_never_updated_or_deleted(office):
    office.two_children()
    office.issued()
    for statement in (
        "UPDATE invoices SET total = 0",
        "DELETE FROM invoices",
        "UPDATE invoice_lines SET amount = 0",
        "DELETE FROM invoice_lines",
    ):
        with pytest.raises(DBAPIError, match="never updated or deleted"):
            with office.db.session() as session:
                session.execute(text(statement))
    assert count(office, InvoiceLine) == 4


def credit_state(office):
    return [(c["lesson_date"], c["amount"], c["remaining"]) for c in ok(office.get("/credits"))]


def test_money_back_waits_for_the_next_invoice(office):
    family = office.two_children()
    first = office.issued()
    office.refund(family, 2, 391, "2026-10-12")
    office.refund(family, 1, 390, "2026-10-05")
    assert office.issue() == []  # only credits: no invoice
    assert office.invoice(first["id"])["total"] == 15560
    office.enrol(family, 1, term=TERM2, price=500)
    second = office.issued(TERM2)
    assert [
        (line["kind"], line["lesson_date"], line["amount"]) for line in second["lines"]
    ] == [
        ("course", None, 500),
        ("money_back", "2026-10-05", -390),
        ("money_back", "2026-10-12", -110),
    ]
    assert (second["total"], second["state"]) == (0, "paid")
    assert second["lines"][1]["course_name_en"] == "Violin 45 min"
    assert credit_state(office) == [("2026-10-05", 390, 0), ("2026-10-12", 391, 281)]
    # The rest carries on.
    office.enrol(family, 1, "theory", 2900, term=TERM2)
    third = office.issued(TERM2)
    assert [(line["kind"], line["amount"]) for line in third["lines"]] == [
        ("course", 2900),
        ("money_back", -281),
    ]
    used = ok(office.get("/credits"))[1]["uses"]
    assert [(u["invoice_number"], u["amount"]) for u in used] == [
        (second["number"], 110),
        (third["number"], 281),
    ]


def test_money_back_is_counted_once(office):
    family = office.family()
    data = office.refund(family, 1, 390, "2026-10-05")
    office.event("school.refund_due", data)  # said again
    office.event("school.refund_due", {**data, "refund_id": uid(999)})  # the same lesson
    assert credit_state(office) == [("2026-10-05", 390, 390)]


def test_the_office_records_money_back_as_repaid(office):
    family = office.family()
    office.refund(family, 1, 390, "2026-10-05")
    (credit,) = ok(office.get("/credits"))
    repaid = ok(office.post(f"/credits/{credit['id']}/repaid", {"note": " převodem "}))
    assert repaid["remaining"] == 0
    assert repaid["uses"] == [
        {
            "invoice_id": None,
            "invoice_number": None,
            "amount": 390,
            "note": "převodem",
            "date": "2026-08-18",
        }
    ]
    refused(office.post(f"/credits/{credit['id']}/repaid", {}), 409, "credit_used")
    refused(office.post(f"/credits/{uid(1)}/repaid", {}), 404, "credit_not_found")
    office.enrol(family, 1)
    assert [line["kind"] for line in office.issued()["lines"]] == ["course"]


def test_only_what_is_left_is_repaid(office):
    family = office.family()
    office.refund(family, 1, 390, "2026-10-05")
    office.enrol(family, 1, price=100)
    office.issued()
    (credit,) = ok(office.get("/credits"))
    assert credit["remaining"] == 290
    repaid = ok(office.post(f"/credits/{credit['id']}/repaid"))
    assert [u["amount"] for u in repaid["uses"]] == [100, 290]
