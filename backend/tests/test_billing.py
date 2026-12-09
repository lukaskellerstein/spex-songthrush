from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from st_billing import cards, instruments, invoicing, main, models, money, payments, payroll
from st_common import clock, events
from st_common.db import Database
from st_common.errors import ApiError

D = date
PRICES = {"individual_30": 5400, "individual_45": 7800, "individual_60": 10200, "theory": 2900,
          "songbirds": 3200, "ensemble": 2400, "rent": 900, "deposit": 2000}


def at(day, hour=12):
    clock.freeze(datetime.combine(day, time(hour)))


@pytest.fixture
def db(pg_url):
    yield Database.fresh(pg_url("billing"), models.Base)
    clock.freeze(None)


class World:
    def __init__(self, db, s):
        self.s, self.app, self.n = s, main.create(db), 0
        at(D(2026, 8, 18))
        self.send("year.saved", {"id": "y", "name": "2026/27", "terms": [
            {"id": "t1", "number": 1, "starts": "2026-09-01", "ends": "2027-01-31"},
            {"id": "t2", "number": 2, "starts": "2027-02-01", "ends": "2027-06-30"}]})
        invoicing.set_prices(s, "y", PRICES)
        for f in ("f1", "f2"):
            self.family(f)

    def send(self, type_, payload):
        self.app.state.handlers[type_](self.s, payload)
        self.s.flush()

    def family(self, id):
        self.send("family.saved", {"id": id, "name": f"Family {id}", "email": f"{id}@example.com", "phone": "1",
                                   "language": "cs"})

    def enrol(self, id, family="f1", student=None, code="individual_45", total=20, billable=None, term="t1",
              status="active"):
        self.send("enrolment.saved", {
            "id": id, "family_id": family, "student_id": student or id, "student_name": student or id,
            "term_id": term, "year_id": "y", "course_id": code, "course_name_cs": code, "course_name_en": code,
            "price_code": code, "teacher_id": "anna", "total_lessons": total,
            "billable_lessons": total if billable is None else billable, "status": status, "starts": "2026-09-01"})

    def invoices(self, family="f1"):
        self.s.flush()
        return list(self.s.scalars(select(models.Invoice).where(models.Invoice.family_id == family)
                                   .order_by(models.Invoice.number)))

    def lines(self, invoice):
        return sorted((x.kind, x.amount) for x in self.s.scalars(
            select(models.Line).where(models.Line.invoice_id == invoice.id)))

    def events(self, type_):
        self.s.flush()
        return [e.payload for e in self.s.scalars(select(events.Outbox).where(events.Outbox.type == type_)
                                                  .order_by(events.Outbox.id))]


@pytest.fixture
def w(db):
    with db.session() as s:
        yield World(db, s)


def code(fn, *a):
    with pytest.raises(ApiError) as e:
        fn(*a)
    return e.value.code


def test_amounts_round_down():
    assert money.part_price(7800, 11, 19) == 4515  # 4515.78...
    assert money.lesson_value(7800, 19) == 410
    assert money.sibling_discount({"a": 7800, "b": 2915}) == 2915 - 2623  # b pays floor(2915 * 0.9)
    assert money.sibling_discount({"a": 5400}) == 0
    assert money.sibling_discount({"a": 5400, "b": 5400}) == 540
    assert money.sibling_discount({"a": 7800, "b": 2915}, 15) == 2915 - 2477  # b pays floor(2915 * 0.85)
    assert money.sibling_discount({"a": 5400, "b": 5400, "c": 5400}, 15) == 2 * (5400 - 4590)
    assert money.sibling_discount({"a": 5400}, 15) == 0


def test_one_invoice_per_family_with_discount_and_no_double_billing(w):
    w.enrol("e1", student="anna", code="individual_45")
    w.enrol("e2", student="bob", code="individual_30")
    w.enrol("e3", student="bob", code="theory")       # bob 8300 > anna 7800: anna gets the 10 %
    w.enrol("e4", family="f2", code="theory", billable=11, total=19)
    assert invoicing.send(w.s, "t1") == 2
    (mine,), (other,) = w.invoices("f1"), w.invoices("f2")
    assert (mine.number, other.number) == ("2026-0001", "2026-0002")
    assert w.lines(mine) == [("course", 2900), ("course", 5400), ("course", 7800), ("discount", -780)]
    assert mine.total == 15320 and mine.due == D(2026, 9, 1) and other.total == 2900 * 11 // 19
    assert w.events("invoice.sent")[0]["vs"] == "20260001"
    assert invoicing.send(w.s, "t1") == 0


def test_a_sibling_joining_after_the_invoice_gets_a_second_one_with_a_correct_discount(w):
    w.enrol("e1", student="anna", code="theory")
    invoicing.send(w.s, "t1")
    w.enrol("e2", student="bob", code="individual_60")   # bob is now the highest; anna's 10 % applies
    assert invoicing.send(w.s, "t1") == 1
    second = w.invoices()[1]
    assert w.lines(second) == [("course", 10200), ("discount", -290)] and second.total == 9910


def test_term_two_gives_15_percent_on_courses_and_rent_and_term_one_stays_at_10(w):
    violin = instruments.add(w.s, "V-01", "violin", "1/2")
    w.enrol("a1", student="anna")                      # 7800, pays in full
    w.enrol("b1", student="bob", code="theory")        # 2900
    instruments.rent(w.s, violin.id, "bob", "t1")      # bob: 2900 + 900 rent = 3800, deposit left out
    invoicing.send(w.s, "t1")
    assert ("discount", -290) in w.lines(w.invoices()[0])  # old rule: 10 % of the course only
    w.enrol("a2", student="anna", term="t2")
    w.enrol("b2", student="bob", code="theory", term="t2")
    invoicing.send(w.s, "t2")
    # bob 2900 + 900 = 3800 -> floor(3800 * 0.85) = 3230, so 570 off; deposit not charged again
    assert w.lines(w.invoices()[1]) == [("course", 2900), ("course", 7800), ("discount", -570), ("rent", 900)]


def test_a_late_sibling_in_the_old_term_still_gets_10_and_in_the_new_term_15(w):
    w.enrol("a1", student="anna")
    w.enrol("a2", student="anna", term="t2")
    invoicing.send(w.s, "t1")
    invoicing.send(w.s, "t2")
    w.enrol("b1", student="bob", code="theory")
    w.enrol("b2", student="bob", code="theory", term="t2")
    invoicing.send(w.s, "t1")
    invoicing.send(w.s, "t2")
    assert [w.lines(i) for i in w.invoices()][2:] == [[("course", 2900), ("discount", -290)],
                                                      [("course", 2900), ("discount", -435)]]


def test_numbers_have_no_gaps_even_when_sending_fails(w):
    w.enrol("e1")
    w.enrol("e2", family="f2", code="unpriced")
    with pytest.raises(ApiError):
        with w.s.begin_nested():
            invoicing.send(w.s, "t1")
    w.enrol("e2", family="f2", code="theory")
    invoicing.send(w.s, "t1")
    assert [i.number for i in w.invoices("f1") + w.invoices("f2")] == ["2026-0001", "2026-0002"]


def test_money_back_goes_on_the_following_invoice(w):
    w.enrol("e1", total=19)
    invoicing.send(w.s, "t1")
    at(D(2027, 1, 18))
    w.enrol("n1", term="t2", total=20)
    w.send("refund.due", {"lesson_id": "L1", "enrolment_id": "e1", "family_id": "f1", "term_id": "t1",
                          "date": "2026-09-08"})
    w.send("refund.due", {"lesson_id": "L1", "enrolment_id": "e1", "family_id": "f1", "term_id": "t1",
                          "date": "2026-09-08"})
    invoicing.send(w.s, "t2")
    last = w.invoices()[-1]
    assert w.lines(last) == [("course", 7800), ("refund", -410)] and last.number == "2027-0001"
    assert invoicing.pending_refunds(w.s) == []


def test_money_back_larger_than_the_invoice_waits(w):
    w.enrol("e1", total=19)
    invoicing.send(w.s, "t1")
    w.send("refund.due", {"lesson_id": "L1", "enrolment_id": "e1", "family_id": "f1", "term_id": "t1",
                          "date": "2026-09-08"})
    w.enrol("n1", term="t2", code="theory", billable=1, total=20)  # 145 CZK
    invoicing.send(w.s, "t2")
    assert w.invoices()[-1].total == 145 and len(invoicing.pending_refunds(w.s)) == 1


BANK = "date;amount;currency;variable_symbol;account_name;message\n"


def test_bank_file_pays_exact_matches_and_lists_the_rest(w):
    w.enrol("e1")
    invoicing.send(w.s, "t1")
    text = BANK + ("2026-09-03;7800.00;CZK;20260001;Novakova Jana;Songthrush\n"
                   "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby\n"
                   "2026-09-04;100.00;CZK;20260001;Novakova Jana;again\n")
    assert payments.load(w.s, text) == {"matched": 1, "unmatched": 2, "duplicates": 0}
    assert w.invoices()[0].paid_on == D(2026, 9, 3)
    # the same file again, and an overlapping one
    assert payments.load(w.s, text) == {"matched": 0, "unmatched": 0, "duplicates": 3}
    more = text + "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby\n"
    assert payments.load(w.s, more) == {"matched": 0, "unmatched": 1, "duplicates": 3}


def test_part_payments_are_sorted_out_by_hand(w):
    w.enrol("e1")
    invoicing.send(w.s, "t1")
    payments.load(w.s, BANK + "2026-09-03;4000;CZK;20260001;A;x\n2026-09-10;3800;CZK;20260001;A;x\n")
    first, second = payments.unmatched(w.s)
    payments.assign(w.s, first.id, "2026-0001")
    assert w.invoices()[0].paid_on is None and invoicing.outstanding(w.s, w.invoices()[0]) == 3800
    payments.assign(w.s, second.id, "2026-0001")
    assert w.invoices()[0].paid_on == D(2026, 9, 10)


def test_a_broken_bank_file_changes_nothing(w):
    assert code(payments.load, w.s, "hello\n1;2\n") == "bad_file"
    assert code(payments.load, w.s, BANK + "2026-09-03;abc;CZK;1;A;x\n") == "bad_file"


def test_card_payment_through_the_fake_provider(w):
    w.enrol("e1")
    invoicing.send(w.s, "t1")
    invoice = w.invoices()[0]
    assert code(cards.start, w.s, "f2", invoice.id) == "not_found"
    url = cards.start(w.s, "f1", invoice.id)
    session = url.rsplit("/", 1)[1]
    cards.complete(w.s, "f1", session, "declined")
    assert invoice.paid_on is None
    session = cards.start(w.s, "f1", invoice.id).rsplit("/", 1)[1]
    cards.complete(w.s, "f1", session, "paid")
    assert invoice.paid_on and code(cards.complete, w.s, "f1", session, "paid") == "wrong_status"


def test_reminder_after_7_days_and_block_after_30_until_paid(w):
    w.enrol("e1")
    invoicing.send(w.s, "t1")  # 18 Aug, due 1 Sep
    at(D(2026, 9, 7))
    invoicing.chase(w.s)
    assert w.events("invoice.reminder") == []
    at(D(2026, 9, 8))
    invoicing.chase(w.s)
    invoicing.chase(w.s)
    assert len(w.events("invoice.reminder")) == 1
    at(D(2026, 10, 1))
    invoicing.chase(w.s)
    assert w.events("family.block_changed") == [{"family_id": "f1", "blocked": True}]
    assert [i.number for i in invoicing.long_unpaid(w.s)] == ["2026-0001"]
    payments.load(w.s, BANK + "2026-10-01;7800;CZK;20260001;A;x\n")
    assert w.events("family.block_changed")[-1] == {"family_id": "f1", "blocked": False}


def test_instrument_rent_and_deposit(w):
    violin = instruments.add(w.s, "V-01", "violin", "1/2")
    w.enrol("e1", student="anna")
    w.enrol("e2", student="bob", code="theory")
    rental = instruments.rent(w.s, violin.id, "bob", "t1")
    assert code(instruments.rent, w.s, violin.id, "anna", "t1") == "instrument_unavailable"
    invoicing.send(w.s, "t1")
    first = w.invoices()[0]
    assert w.lines(first) == [("course", 2900), ("course", 7800), ("deposit", 2000), ("discount", -290),
                              ("rent", 900)]
    w.enrol("n1", student="anna", term="t2")
    invoicing.send(w.s, "t2")
    # deposit once; from term 2 rent counts too, and bob (900) is the later child: 15 % of 900
    assert w.lines(w.invoices()[1]) == [("course", 7800), ("discount", -135), ("rent", 900)]
    assert code(instruments.pay_back_deposit, w.s, rental.id) == "deposit_not_due"
    instruments.give_back(w.s, rental.id, "good", good=True, repair=False)
    assert code(instruments.pay_back_deposit, w.s, rental.id) == "deposit_not_due"  # never paid
    payments.load(w.s, BANK + f"2026-09-01;{first.total};CZK;20260001;A;x\n")
    instruments.pay_back_deposit(w.s, rental.id)
    instruments.set_repair(w.s, violin.id, True)
    assert code(instruments.rent, w.s, violin.id, "anna", "t1") == "instrument_unavailable"


def lesson(w, id, state="taught", kind="individual", day="2026-09-08", minutes=45, teacher="anna"):
    w.send("lesson.saved", {"id": id, "teacher_id": teacher, "teacher_name": "Anna", "date": day,
                            "minutes": minutes, "kind": kind, "state": state})


def test_a_month_closes_only_when_marked_and_never_changes(w):
    lesson(w, "a")
    lesson(w, "b", kind="group", minutes=60)
    lesson(w, "c", state="cancelled")
    lesson(w, "d", state="unmarked")
    payroll.set_rate(w.s, "anna", 400, 500)
    at(D(2026, 10, 2))
    assert code(payroll.close, w.s, 2026, 9) == "month_unmarked"
    lesson(w, "d", minutes=30)
    payroll.close(w.s, 2026, 9)
    assert w.events("month.closed") == [{"year": 2026, "month": 9}]
    before = payroll.file(w.s, 2026, 9)
    assert "Anna;1,25;1,00;400;500;1000" in before
    lesson(w, "e")
    payroll.set_rate(w.s, "anna", 999, 999)
    assert payroll.file(w.s, 2026, 9) == before
    assert code(payroll.close, w.s, 2026, 9) == "month_closed"
    assert code(payroll.close, w.s, 2026, 10) == "month_not_over"


def test_invoices_survive_erasure(w, db):
    w.enrol("e1")
    invoicing.send(w.s, "t1")
    w.send("family.erased", {"id": "f1"})
    assert w.invoices() and w.s.get(models.Family, "f1") is None


def test_access_rules(w, db):
    w.enrol("e1")
    invoicing.send(w.s, "t1")
    invoice = w.invoices()[0]
    w.s.commit()

    def client(role, family=""):
        return TestClient(w.app, headers={"x-user-id": "u", "x-role": role, "x-family-id": family})

    assert client("parent", "f1").get("/api/billing/me/invoices").json()[0]["number"] == "2026-0001"
    assert client("parent", "f2").get("/api/billing/me/invoices").json() == []
    assert client("parent", "f2").post(f"/api/billing/me/invoices/{invoice.id}/card").status_code == 404
    assert client("parent", "f1").get("/api/billing/invoices").status_code == 403
    assert client("teacher").get("/api/billing/invoices").status_code == 403
    assert client("office").put("/api/billing/prices/y", json={"theory": 1}).status_code == 403
    assert client("director").put("/api/billing/prices/y", json={"theory": 3000}).status_code == 200
    for path in ("invoices", "unpaid", "payments/unmatched", "refunds", "instruments", "rentals", "students",
                 "terms", "preview?term_id=t1", "payroll?year=2026&month=9", "prices/y", "rates", "overview"):
        assert client("office").get(f"/api/billing/{path}").status_code == 200, path


def test_swapping_a_rented_instrument_charges_rent_and_deposit_once(w):
    small = instruments.add(w.s, "V-1", "violin", "1/2")
    big = instruments.add(w.s, "V-2", "violin", "3/4")
    flute = instruments.add(w.s, "F-1", "flute")
    w.enrol("e1", student="anna")
    first = instruments.rent(w.s, small.id, "anna", "t1")
    invoicing.send(w.s, "t1")
    instruments.give_back(w.s, first.id, "good", good=True, repair=False)
    second = instruments.rent(w.s, big.id, "anna", "t1")
    assert invoicing.send(w.s, "t1") == 0
    assert not instruments.deposit_due(w.s, first) and second.deposit_invoice_id
    instruments.rent(w.s, flute.id, "anna", "t1")  # another instrument is a second rental
    invoicing.send(w.s, "t1")
    assert w.lines(w.invoices()[-1]) == [("deposit", 2000), ("rent", 900)]


def test_swapping_before_the_invoice_also_charges_once(w):
    small = instruments.add(w.s, "V-1", "violin", "1/2")
    big = instruments.add(w.s, "V-2", "violin", "3/4")
    w.enrol("e1", student="anna")
    first = instruments.rent(w.s, small.id, "anna", "t1")
    instruments.give_back(w.s, first.id, "good", good=True, repair=False)
    instruments.rent(w.s, big.id, "anna", "t1")
    invoicing.send(w.s, "t1")
    assert w.lines(w.invoices()[0]) == [("course", 7800), ("deposit", 2000), ("rent", 900)]


def test_the_office_sees_which_lessons_hold_up_the_month(w):
    lesson(w, "d", state="unmarked", day="2026-09-15")
    assert payroll.month(w.s, 2026, 9)["unmarked_lessons"] == [{"date": "2026-09-15", "teacher": "Anna"}]
