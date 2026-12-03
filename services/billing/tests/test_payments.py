"""Card payments, the bank statement, sorting by hand, reminders and the block."""

import json

from app import card, rules

from .conftest import at, bank, ok, refused, statement, uid


def invoiced(office, language="cs"):
    family = office.two_children(language)
    return family, office.issued()  # 15 560, symbol 20260001, due 2026-09-01


def state(office, invoice):
    shown = office.invoice(invoice["id"])
    return shown["state"], shown["paid"], shown["outstanding"]


UNPAID = ("unpaid", "0.00", "15560.00")
PAID = ("paid", "15560.00", "0.00")


def start(office, family, invoice) -> str:
    return ok(office.parent(family, "POST", f"/family/invoices/{invoice['id']}/pay"))["url"]


def page(office, url):
    response = office.http.get(url.removeprefix("/api/billing"))
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    return response.text


# --- card --------------------------------------------------------------------------------


def test_the_success_card_pays_through_a_signed_callback(office):
    family, invoice = invoiced(office)
    url = start(office, family, invoice)
    assert url.startswith("/api/billing/fakecard/")
    shown = page(office, url)
    assert "2026-0001" in shown and "15\xa0560\xa0Kč" in shown and 'lang="cs"' in shown
    assert f"/family/invoices/{invoice['id']}" in shown and '<form id="pay">' in shown
    assert ok(office.submit_card(url, "4242 4242 4242 4242")) == {"status": "succeeded"}
    assert state(office, invoice) == PAID
    ((target, body, headers),) = office.sent
    assert target == "http://127.0.0.1:8000/card/callback"
    assert headers[card.SIGNATURE_HEADER] == rules.signature(
        office.app.state.settings.card_callback_secret, body
    )
    assert json.loads(body)["amount"] == "15560.00"
    # Counted once however often the callback comes; the payment cannot be repeated.
    ok(office.http.post("/card/callback", content=body, headers=headers))
    ok(office.http.post("/card/callback", content=body, headers=headers))
    assert state(office, invoice) == PAID
    refused(
        office.parent(family, "POST", f"/family/invoices/{invoice['id']}/pay"), 409, "invoice_paid"
    )
    refused(office.submit_card(url, "4242424242424242"), 409, "invoice_paid")
    assert "už je zaplacená" in page(office, url) and '<form id="pay" hidden>' in page(office, url)


def test_a_declined_card_leaves_the_invoice_unpaid_and_may_be_retried(office):
    family, invoice = invoiced(office, "en")
    url = start(office, family, invoice)
    assert 'lang="en"' in page(office, url) and "Test payment page" in page(office, url)
    assert ok(office.submit_card(url, "4000000000000002")) == {"status": "declined"}
    assert state(office, invoice) == UNPAID
    assert start(office, family, invoice) == url  # the same payment, so never twice
    assert ok(office.submit_card(url, "4242424242424242")) == {"status": "succeeded"}
    assert state(office, invoice) == PAID
    # A late repeat of the decline changes nothing.
    _, body, headers = office.sent[0]
    ok(office.http.post("/card/callback", content=body, headers=headers))
    assert state(office, invoice) == PAID


def test_an_unknown_card_sends_no_callback(office):
    family, invoice = invoiced(office)
    url = start(office, family, invoice)
    refused(office.submit_card(url, "1234 5678 9012 3456"), 422, "card_number_unknown")
    assert office.sent == []
    assert state(office, invoice) == UNPAID


def test_a_forged_callback_is_refused(office):
    family, invoice = invoiced(office)
    payment_id = start(office, family, invoice).rsplit("/", 1)[1]
    body = json.dumps(
        {"payment_id": payment_id, "status": "succeeded", "amount": "15560.00"}
    ).encode()
    wrong = rules.signature("another secret of the same length ......", body)
    for headers in ({}, {card.SIGNATURE_HEADER: wrong}):
        refused(office.http.post("/card/callback", content=body, headers=headers), 403,
                "bad_signature")
    assert state(office, invoice) == UNPAID

    def signed(data: bytes):
        secret = office.app.state.settings.card_callback_secret
        headers = {card.SIGNATURE_HEADER: rules.signature(secret, data)}
        return office.http.post("/card/callback", content=data, headers=headers)

    refused(signed(b"not json"), 422, "invalid_request")
    refused(signed(body.replace(b"15560.00", b"1.00")), 422, "invalid_request")
    refused(signed(body.replace(payment_id.encode(), uid(1).encode())), 404, "payment_not_found")
    assert state(office, invoice) == UNPAID


def test_the_page_needs_the_csrf_header_and_an_existing_payment(office):
    family, invoice = invoiced(office)
    path = start(office, family, invoice).removeprefix("/api/billing")
    refused(office.http.post(path, json={"card_number": "4242424242424242"}), 403,
            "csrf_header_missing")
    refused(office.http.get(f"/fakecard/{uid(1)}"), 404, "payment_not_found")
    refused(office.submit_card(f"/fakecard/{uid(1)}", "4242424242424242"), 404, "payment_not_found")


def test_a_failing_callback_says_so(office):
    family, invoice = invoiced(office)
    url = start(office, family, invoice)
    office.app.state.card.send = lambda *args: 0
    refused(office.submit_card(url, "4242424242424242"), 502, "card_callback_failed")
    assert state(office, invoice) == UNPAID


def test_the_card_charges_what_is_outstanding(office):
    family, invoice = invoiced(office)
    before = start(office, family, invoice)
    ok(office.upload(bank("560.50")))
    ok(office.assign(office.row(amount="560.50"), invoice))
    refused(office.submit_card(before, "4242424242424242"), 409, "payment_outdated")
    after = start(office, family, invoice)
    assert after != before and "14\xa0999,50\xa0Kč" in page(office, after)
    ok(office.submit_card(after, "4242424242424242"))
    assert state(office, invoice) == PAID


def test_money_taken_is_recorded_even_if_the_invoice_was_paid_meanwhile(office):
    family, invoice = invoiced(office)
    url = start(office, family, invoice)
    held = []
    office.app.state.card.send = lambda url, body, headers: held.append((body, headers)) or 200
    ok(office.submit_card(url, "4242424242424242"))
    ok(office.upload(bank("15560.00", "20260001")))
    assert state(office, invoice) == PAID
    body, headers = held[0]
    ok(office.http.post("/card/callback", content=body, headers=headers))
    assert state(office, invoice) == ("paid", "31120.00", "0.00")  # overpaid, and visible


# --- the bank file -----------------------------------------------------------------------

IDEA = (
    "2026-09-03;15560.00;CZK;20260001;Novakova Jana;Songthrush Eliska",
    "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby",
)


def test_the_exact_symbol_and_full_amount_mark_it_paid_once(office):
    _, invoice = invoiced(office)
    assert ok(office.upload(*IDEA)) == {"new": 2, "known": 0, "paid": 1, "unmatched": 1}
    assert state(office, invoice) == PAID
    assert [(r["state"], r["invoice_number"], r["amount"]) for r in office.rows()] == [
        ("unmatched", None, "5400.00"),
        ("matched", "2026-0001", "15560.00"),
    ]
    assert ok(office.upload(*IDEA)) == {"new": 0, "known": 2, "paid": 0, "unmatched": 0}
    overlapping = (IDEA[1], "2026-09-05;100.00;CZK;;A;b")
    assert ok(office.upload(*overlapping)) == {"new": 1, "known": 1, "paid": 0, "unmatched": 1}
    assert len(office.rows()) == 3
    assert state(office, invoice) == PAID


def test_everything_else_is_unmatched(office):
    _, invoice = invoiced(office)
    wrong = [
        bank("15560.00"),
        bank("15560.00", "20260099"),
        bank("15000.00", "20260001"),
        bank("15561.00", "20260001"),
        bank("15560.00", "20260001", "EUR"),
        bank("-15560.00", "20260001"),
        bank("15560.00", "020260001"),
    ]
    assert ok(office.upload(*wrong))["unmatched"] == len(wrong)
    assert state(office, invoice) == UNPAID
    # The second payment of a paid invoice, in the same file or a later one.
    full = bank("15560.00", "20260001", note="first")
    again = bank("15560.00", "20260001", note="second")
    assert ok(office.upload(full, again)) == {"new": 2, "known": 0, "paid": 1, "unmatched": 1}
    assert office.row(message="first")["state"] == "matched"
    assert office.row(message="second")["state"] == "unmatched"


def test_two_equal_rows_of_one_file_are_two_payments(office):
    _, invoice = invoiced(office)
    row = bank("7780.00")
    assert ok(office.upload(row, row)) == {"new": 2, "known": 0, "paid": 0, "unmatched": 2}
    assert ok(office.upload(row, row, row)) == {"new": 1, "known": 2, "paid": 0, "unmatched": 1}
    assert ok(office.upload(row)) == {"new": 0, "known": 1, "paid": 0, "unmatched": 0}


def test_a_malformed_file_stores_nothing(office):
    invoiced(office)
    raw = statement(IDEA[0], "2026-09-04;5400,00;CZK;;Petr;x")
    assert refused(office.upload(raw=raw), 422, "bank_file_invalid") == {"line": 3}
    assert refused(office.upload(raw=b"nonsense"), 422, "bank_file_invalid") == {"line": 1}
    assert office.rows() == []
    cp1250 = statement(bank("1.00", name="Dvořáková Žofie")).decode().encode("cp1250")
    ok(office.upload(raw=cp1250))
    assert office.rows()[0]["account_name"] == "Dvořáková Žofie"


# --- by hand -----------------------------------------------------------------------------


def test_assigned_amounts_pay_the_invoice_and_can_be_undone(office):
    _, invoice = invoiced(office)
    ok(office.upload(bank("10000.00", note="a"), bank("5559.99", note="b"), bank("0.01", note="c"),
                     bank("1.00", note="d")))
    first = ok(office.assign(office.row(message="a"), invoice))
    assert (first["state"], first["invoice_number"]) == ("assigned", "2026-0001")
    ok(office.assign(office.row(message="b"), invoice))
    assert state(office, invoice) == ("unpaid", "15559.99", "0.01")
    ok(office.assign(office.row(message="c"), invoice))
    assert state(office, invoice) == PAID
    refused(office.assign(office.row(message="d"), invoice), 409, "invoice_paid")
    refused(office.assign(office.row(message="a"), invoice), 409, "bank_row_state")
    undone = ok(office.undo(office.row(message="c")))
    assert (undone["state"], undone["invoice_id"]) == ("unmatched", None)
    assert state(office, invoice) == ("unpaid", "15559.99", "0.01")
    refused(office.undo(office.row(message="c")), 409, "bank_row_state")
    # And assigned again.
    ok(office.assign(office.row(message="c"), invoice))
    assert state(office, invoice) == PAID


def test_an_automatic_match_can_be_undone(office):
    _, invoice = invoiced(office)
    ok(office.upload(IDEA[0]))
    ok(office.undo(office.row(state="matched")))
    assert state(office, invoice) == UNPAID
    assert office.rows()[0]["state"] == "unmatched"


def test_what_cannot_be_assigned(office):
    _, invoice = invoiced(office)
    ok(office.upload(bank("100.00", currency="EUR", note="eur"), bank("-100.00", note="out"),
                     bank("0", note="zero"), bank("5.00", note="ok")))
    for note in ("eur", "out", "zero"):
        row = office.row(message=note)
        assert row["assignable"] is False
        refused(office.assign(row, invoice), 409, "bank_row_not_assignable")
    refused(office.assign(office.row(message="ok"), {"id": uid(1)}), 404, "invoice_not_found")
    refused(office.assign({"id": uid(1)}, invoice), 404, "bank_row_not_found")
    assert state(office, invoice) == UNPAID


def test_setting_aside_needs_a_note(office):
    _, invoice = invoiced(office)
    ok(office.upload(bank("-100.00")))
    row = office.rows()[0]
    for body in ({}, {"note": ""}, {"note": "   "}):
        refused(office.post(f"/bank/rows/{row['id']}/aside", body), 422, "invalid_request")
    aside = ok(office.post(f"/bank/rows/{row['id']}/aside", {"note": "poplatek banky"}))
    assert (aside["state"], aside["note"]) == ("aside", "poplatek banky")
    refused(office.post(f"/bank/rows/{row['id']}/aside", {"note": "x"}), 409, "bank_row_state")
    refused(office.assign(row, invoice), 409, "bank_row_state")
    back = ok(office.undo(row))
    assert (back["state"], back["note"]) == ("unmatched", None)


# --- reminders and the block --------------------------------------------------------------


def reminders(office):
    office.job()
    return office.events("billing.reminder_due")


def blocks(office):
    return [(e["blocked"], e["version"]) for e in office.events("billing.family_block_changed")]


def test_one_reminder_seven_days_after_due(office):
    family, invoice = invoiced(office)
    at("2026-09-07")  # due + 6
    assert reminders(office) == []
    ok(office.upload(bank("60.00")))
    ok(office.assign(office.rows()[0], invoice))
    at("2026-09-08")
    due = reminders(office)
    assert due == [
        {
            "invoice_id": invoice["id"],
            "number": "2026-0001",
            "family_id": family,
            "total": 15560,
            "outstanding": "15500.00",
            "due_date": "2026-09-01",
            "variable_symbol": "20260001",
            "account_name": "Songthrush",
            "account_number": "1000000001/0100",
            "card": True,
        }
    ]
    assert reminders(office) == due
    at("2026-10-20")
    assert reminders(office) == due


def test_no_reminder_for_an_invoice_paid_before(office):
    invoiced(office)
    ok(office.upload(IDEA[0]))
    at("2026-10-20")
    assert reminders(office) == []
    assert blocks(office) == []
    assert ok(office.get("/unpaid")) == []


def test_unpaid_list_and_block_thirty_days_after_due(office):
    family, invoice = invoiced(office)
    at("2026-09-30")  # due + 29
    office.job()
    assert ok(office.get("/unpaid")) == [] and blocks(office) == []
    at("2026-10-01")
    office.job()
    assert ok(office.get("/unpaid")) == [
        {
            "family_id": family,
            "family_name": "Rodina 1",
            "parent_name": "Rodič 1",
            "email": "family1@home.test",
            "phone": "+420 111",
            "owed": "15560.00",
            "invoices": [
                {
                    "id": invoice["id"],
                    "number": "2026-0001",
                    "due_on": "2026-09-01",
                    "total": 15560,
                    "outstanding": "15560.00",
                }
            ],
        }
    ]
    assert office.events("billing.family_block_changed") == [
        {"family_id": family, "blocked": True, "version": 1}
    ]
    office.job()
    assert blocks(office) == [(True, 1)]  # only on a change
    # A part is not enough.
    ok(office.upload(bank("560.00", note="part")))
    ok(office.assign(office.row(message="part"), invoice))
    assert blocks(office) == [(True, 1)]
    assert ok(office.get("/unpaid"))[0]["owed"] == "15000.00"
    # Paid in full: unblocked at once; undone: blocked again.
    ok(office.upload(bank("15000.00", note="rest")))
    ok(office.assign(office.row(message="rest"), invoice))
    assert blocks(office) == [(True, 1), (False, 2)]
    assert ok(office.get("/unpaid")) == []
    ok(office.undo(office.row(message="rest")))
    assert blocks(office) == [(True, 1), (False, 2), (True, 3)]


def test_a_card_or_a_matched_row_unblocks_too(office):
    family, invoice = invoiced(office)
    at("2026-10-01")
    office.job()
    ok(office.pay_by_card(family, invoice))
    assert blocks(office) == [(True, 1), (False, 2)]
    office.enrol(family, 3)
    second = office.issued()
    at("2026-11-20")
    office.job()
    ok(office.upload(bank(f"{second['total']}.00", second["variable_symbol"])))
    assert blocks(office) == [(True, 1), (False, 2), (True, 3), (False, 4)]


def test_blocked_while_any_invoice_is_that_late(office):
    family, first = invoiced(office)
    office.enrol(family, 3)
    second = office.issued()
    at("2026-10-01")
    office.job()
    assert ok(office.get("/unpaid"))[0]["owed"] == f"{first['total'] + second['total']}.00"
    ok(office.pay_by_card(family, first))
    assert blocks(office) == [(True, 1)]
    ok(office.pay_by_card(family, second))
    assert blocks(office) == [(True, 1), (False, 2)]
