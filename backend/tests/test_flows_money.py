from datetime import date

from school import DIRECTOR, FRI, MON, OFFICE, THU, TUE, WED, School

HEADER = "date;amount;currency;variable_symbol;account_name;message\n"


def test_invoices_discount_and_late_start(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00", duration=30)                       # 5400
    s.enrol(TUE, "14:00", first="Ben", duration=60)                          # 10200, same family
    w.call(OFFICE, "GET", "billing", f"/office/invoicing/{s.term1}")
    assert s.issue()["numbers"] == ["2026-0001"]
    invoice = s.invoices(parent)[0]
    assert [(x["kind"], x["amount"]) for x in invoice["lines"]] == [
        ("course", 5400), ("course", 10200), ("discount", -540)]
    assert invoice["total"] == 15060 and invoice["variable_symbol"] == "20260001"
    assert invoice["due_on"] == "2026-08-31" and "vat" not in str(invoice).lower()
    assert s.issue()["issued"] == 0  # nothing is billed twice

    # A third child starts in the middle of the term: only the lessons left, with the discount.
    w.at(date(2026, 11, 2))
    s.enrol(THU, "14:00", first="Cid", duration=45, start_date="2026-11-02")
    other, _ = s.enrol(FRI, "14:00", email="z@example.com", first="Zoe")
    assert s.issue()["numbers"] == ["2026-0002", "2026-0003"]  # no gaps
    extra = s.invoices(parent)[0]
    course = extra["lines"][0]
    assert course["details"]["lessons"] < course["details"]["lessons_total"]
    part = 7800 * course["details"]["lessons"] // course["details"]["lessons_total"]
    assert course["amount"] == part
    assert extra["total"] == part * 90 // 100

    # A cancelled invoice keeps its number; its items can be billed again under a new one.
    zoe = s.invoices(other)[0]
    w.call(OFFICE, "POST", "billing", f"/office/invoices/{zoe['id']}/cancel", json={"reason": "mistake"})
    assert s.issue()["numbers"] == ["2026-0004"]


def test_family_discount_15_with_rent_from_the_second_term(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00", duration=30)                        # 5400
    s.enrol(TUE, "14:00", first="Ben", duration=60)                          # 10200
    w.call(OFFICE, "POST", "billing", "/office/instruments", json={"number": "V1", "kind": "violin", "size": "1/2"})
    violin = w.call(OFFICE, "GET", "billing", "/office/instruments")["instruments"][0]["id"]
    w.call(OFFICE, "POST", "billing", "/office/rentals",
           json={"instrument_id": violin, "child_id": anna, "term_id": s.term1})
    s.issue()
    first = s.invoices(parent)[0]
    # The first term keeps the old rule: 10 % on courses, none on rent. Nothing about it changes later.
    assert [(x["kind"], x["amount"]) for x in first["lines"]] == [
        ("course", 5400), ("course", 10200), ("rent", 900), ("deposit", 2000), ("discount", -540)]
    assert first["lines"][-1]["details"]["percent"] == 10

    w.at(date(2027, 1, 18))
    s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-25"})
    for c in s.portal(parent)["continuations"]:
        s.post(f"/family/continuations/{c['id']}/confirm", user=parent)
    w.at(date(2027, 1, 20))
    s.issue(s.term2)
    second = next(x for x in s.invoices(parent) if x["id"] != first["id"])
    # Anna: course 5400 + rent 900 = 6300, 15 % off rounds up to 945. Ben pays in full.
    assert [(x["kind"], x["amount"]) for x in second["lines"]] == [
        ("course", 5400), ("course", 10200), ("rent", 900), ("discount", -945)]
    assert second["lines"][-1]["details"] == {"child": "Anna Test", "percent": 15}
    assert second["total"] == 5400 + 10200 + 900 - 945
    # The invoice sent for the first term is as it was.
    again = next(x for x in s.invoices(parent) if x["id"] == first["id"])
    assert (again["lines"], again["total"], again["number"]) == (first["lines"], first["total"], first["number"])


def test_bank_file_card_and_reminders(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, _ = s.enrol(MON, "14:00")
    s.issue()
    invoice = s.invoices(parent)[0]
    content = HEADER + (f"2026-08-20;5000.00;CZK;{invoice['variable_symbol']};N;part\n"
                        "2026-08-20;5400.00;CZK;;Petr;no symbol\n"
                        "2026-08-20;5400.00;CZK;99999999;Petr;unknown\n"
                        "2026-08-20;-100.00;CZK;;Bank;fee\n")
    result = w.call(OFFICE, "POST", "billing", "/office/bank-statement", files={"file": ("s.csv", content.encode())})
    assert result == {"paid": 0, "to_sort": 3, "already_loaded": 0, "outgoing": 1}
    open_payments = w.call(OFFICE, "GET", "billing", "/office/payments?status=unmatched")
    assert sorted(p["reason"] for p in open_payments) == ["no_symbol", "unknown_symbol", "wrong_amount"]

    from billing_app import invoicing

    def daily(day):
        w.at(day)
        with w.use("billing") as db:
            invoicing.daily(db, day)
            db.commit()
        w.pump()

    due = date.fromisoformat(invoice["due_on"])
    daily(date.fromordinal(due.toordinal() + 6))
    assert not w.events_of("billing.reminder.due")
    daily(date.fromordinal(due.toordinal() + 7))
    daily(date.fromordinal(due.toordinal() + 8))
    assert len(w.events_of("billing.reminder.due")) == 1
    assert not w.events_of("billing.family.blocked")
    daily(date.fromordinal(due.toordinal() + 30))
    assert w.events_of("billing.family.blocked")[-1]["blocked"] is True
    assert w.call(OFFICE, "GET", "billing", "/office/unpaid")["overdue_owed"] == 5400

    # The office assigns the part payment; the parent pays the rest by (test) card.
    part = next(p for p in open_payments if p["reason"] == "wrong_amount")
    w.call(OFFICE, "POST", "billing", f"/office/payments/{part['id']}/assign",
           json={"invoice_number": invoice["number"]})
    assert s.invoices(parent)[0]["remaining"] == 400
    url = w.call(parent, "POST", "billing", f"/family/invoices/{invoice['id']}/pay-card")["url"]
    session = url.rsplit("/", 1)[1]
    w.call(parent, "POST", "billing", f"/family/card/{session}/test-result", json={"outcome": "pay"})
    w.call(parent, "POST", "billing", f"/family/card/{session}/test-result", 409, json={"outcome": "pay"})
    assert s.invoices(parent)[0]["status"] == "paid"
    assert w.events_of("billing.family.blocked")[-1]["blocked"] is False


def test_money_back_after_the_term_and_instruments(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00")
    w.call(OFFICE, "POST", "billing", "/office/instruments", json={"number": "V1", "kind": "violin", "size": "1/2"})
    stock = w.call(OFFICE, "GET", "billing", "/office/instruments")
    violin = stock["instruments"][0]["id"]
    rental = w.call(OFFICE, "POST", "billing", "/office/rentals",
                    json={"instrument_id": violin, "child_id": anna, "term_id": s.term1})["id"]
    w.error(OFFICE, "POST", "billing", "/office/rentals", "instrument_not_available",
            json={"instrument_id": violin, "child_id": anna, "term_id": s.term1})
    s.issue()
    first = s.invoices(parent)[0]
    assert [(x["kind"], x["amount"]) for x in first["lines"]] == [
        ("course", 5400), ("rent", 900), ("deposit", 2000)]

    lesson = s.lesson_of(anna, "2026-09-07")
    s.post(f"/office/lessons/{lesson['id']}/cancel", {"by": "teacher"})
    # Not before the term has ended: a make-up lesson can still take place.
    assert w.call(OFFICE, "GET", "billing", "/office/refunds") == []

    w.at(date(2027, 1, 18))
    s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-25"})
    s.post(f"/family/continuations/{s.portal(parent)['continuations'][0]['id']}/confirm", user=parent)

    w.at(date(2027, 2, 2))
    owed = w.call(OFFICE, "GET", "billing", "/office/refunds")
    assert [x["amount"] for x in owed] == [5400 // 19]
    s.issue(s.term2)
    second = s.invoices(parent)[0]
    # The next term: rent again, no second deposit, and the money back.
    assert [x["kind"] for x in second["lines"]] == ["course", "rent", "refund"]
    assert second["lines"][-1]["amount"] == -284 and second["number"] == "2027-0001"
    assert w.call(OFFICE, "GET", "billing", "/office/refunds") == []

    w.call(OFFICE, "POST", "billing", f"/office/rentals/{rental}/return", json={"condition": "good"})
    w.error(OFFICE, "POST", "billing", f"/office/rentals/{rental}/deposit-returned", "deposit_not_paid")
    content = HEADER + f"2027-02-02;{first['total']}.00;CZK;{first['variable_symbol']};N;m\n"
    w.call(OFFICE, "POST", "billing", "/office/bank-statement", files={"file": ("s.csv", content.encode())})
    w.call(OFFICE, "POST", "billing", f"/office/rentals/{rental}/deposit-returned")


def test_teachers_pay_and_closed_months(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00", duration=45)
    cancelled = s.lesson_of(anna, "2026-09-21")
    s.post(f"/office/lessons/{cancelled['id']}/cancel", {"by": "teacher"})
    w.at(date(2026, 9, 30))
    w.error(OFFICE, "POST", "billing", "/office/pay/2026-09/close", "month_not_over")
    w.at(date(2026, 10, 1))
    w.error(OFFICE, "POST", "billing", "/office/pay/2026-09/close", "lessons_unmarked")
    s.mark_all(date(2026, 9, 30))
    w.call(OFFICE, "POST", "billing", "/office/pay/2026-09/close")
    # 7 and 14 September; the 28th is a holiday and the 21st was cancelled.
    row = w.call(OFFICE, "GET", "billing", "/office/pay/2026-09")["rows"][0]
    assert (row["individual_minutes"], row["pay"]) == (90, 600)
    export = w.call(OFFICE, "GET", "billing", "/office/pay/2026-09/export.csv")
    assert "2026-09;Eva;1,50;400;0,00;500;1,50;600" in export

    # A closed month never changes.
    w.call(DIRECTOR, "PUT", "billing", f"/director/rates/{s.eva.id}", json={"individual": 999, "group": 999})
    assert w.call(OFFICE, "GET", "billing", "/office/pay/2026-09")["rows"][0]["pay"] == 600
    lesson = s.lesson_of(anna, "2026-09-14")
    assert s.mark(s.eva, lesson, "excused", expect=409)["detail"]["code"] == "month_closed"
    s.post(f"/office/lessons/{cancelled['id']}/restore", expect=409)
    w.call(s.eva, "GET", "billing", "/office/pay/2026-09", 403)
    w.call(OFFICE, "PUT", "billing", "/director/prices", 403, json={"school_year": "2026/27", "amounts": {}})


def test_overdue_invoice_holds_back_the_next_term_until_paid(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, _ = s.enrol(MON, "14:00", language="en")
    s.issue()  # due 2026-08-31

    from billing_app import invoicing

    w.at(date(2027, 1, 4))
    with w.use("billing") as db:
        invoicing.daily(db, w.now.date())
        db.commit()
    w.pump()
    s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-15"})
    assert any("only after it is paid" in p.read_text() for p in (w.outbox / "email").iterdir())

    row = w.call(OFFICE, "GET", "school", f"/office/continuations?term_id={s.term2}")[0]
    assert row["unpaid"] is True and row["status"] == "pending"
    for user, area in ((parent, "family"), (OFFICE, "office")):
        w.error(user, "POST", "school", f"/{area}/continuations/{row['id']}/confirm", "unpaid_next_term")

    # No new place for the next term either; the running term is not affected.
    second = s.apply("novak@example.com", "Ben")
    spring = {"term": s.term2, "start_date": "2027-02-01"}
    assert s.offer(second, TUE, "14:00", expect=409, **spring)["detail"]["code"] == "unpaid_next_term"
    s.offer(second, TUE, "14:00", start_date="2027-01-05")

    invoice = s.invoices(parent)[0]
    content = HEADER + f"2027-01-04;{invoice['total']}.00;CZK;{invoice['variable_symbol']};N;late\n"
    w.call(OFFICE, "POST", "billing", "/office/bank-statement", files={"file": ("s.csv", content.encode())})

    assert w.call(OFFICE, "GET", "school", f"/office/continuations?term_id={s.term2}")[0]["unpaid"] is False
    s.post(f"/family/continuations/{row['id']}/confirm", user=parent)
    third = s.apply("novak@example.com", "Cyril")
    s.offer(third, WED, "14:00", **spring)
