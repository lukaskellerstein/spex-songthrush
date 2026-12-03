"""The money rules by themselves, with examples computed by hand."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from app import card_page, rules

from .conftest import statement, uid

A, B, C = (UUID(uid(n)) for n in (1, 2, 3))


def charge(student, amount, invoiced=False, number=1):
    return rules.Charge(student, UUID(uid(number)), amount, invoiced)


@pytest.mark.parametrize(
    ("price", "billable", "total", "expected"),
    [
        (5400, 19, 19, 5400),
        (5400, 7, 19, 1989),  # 37800 / 19 = 1989.47
        (7800, 1, 19, 410),
        (7800, 0, 19, 0),
        (7800, 0, 0, 0),
    ],
)
def test_the_price_of_the_lessons_left(price, billable, total, expected):
    assert rules.course_amount(price, billable, total) == expected


@pytest.mark.parametrize(
    ("amount", "discounted"), [(5400, 4860), (1989, 1790), (2905, 2614), (1, 0), (0, 0)]
)
def test_ten_percent_off_rounds_the_discounted_amount_down(amount, discounted):
    assert amount - rules.line_discount(amount) == discounted


def test_the_highest_total_pays_in_full_and_a_tie_goes_to_the_lowest_id():
    assert rules.full_payer({A: 5400, B: 10700}) == B
    assert rules.full_payer({B: 5400, A: 5400, C: 1}) == A


def test_the_discount_is_floored_line_by_line():
    part = rules.course_part(
        [charge(A, 9000, number=1), charge(B, 1989, number=2), charge(B, 1989, number=3)], {}
    )
    assert part.discounts == {B: 398}  # 199 + 199, not 10 % of 3978 rounded
    assert part.amount == 9000 + 3978 - 398


def test_a_further_invoice_holds_the_change_of_each_childs_discount():
    # Invoiced: A 10700 in full, B 5400 less 540. B now takes 10200 more and overtakes.
    charges = [
        charge(A, 7800, True, 1),
        charge(A, 2900, True, 2),
        charge(B, 5400, True, 3),
        charge(B, 10200, number=4),
    ]
    part = rules.course_part(charges, {B: 540})
    assert part.discounts == {A: 1070, B: -540}
    assert [c.amount for c in part.new] == [10200]
    assert part.amount == 10200 - 1070 + 540 == 9670
    assert part.issue


def test_nothing_new_or_nothing_to_pay_makes_no_invoice():
    assert not rules.course_part([charge(A, 100, True)], {}).issue
    assert not rules.course_part([], {}).issue
    # What is new is worth less than the discount that changes with it.
    assert not rules.CoursePart((charge(A, 100),), {B: 100}).issue
    assert not rules.CoursePart((charge(A, 100),), {B: 101}).issue
    assert rules.CoursePart((charge(A, 100),), {B: 99}).issue


def test_money_back_goes_oldest_first_and_never_below_nothing():
    waiting = [
        rules.Waiting(C, date(2026, 10, 5), 400),
        rules.Waiting(A, date(2026, 9, 7), 390),
        rules.Waiting(B, date(2026, 9, 14), 390),
    ]
    assert rules.allocate_credits(waiting, 500) == [(A, 390), (B, 110)]
    assert rules.allocate_credits(waiting, 5000) == [(A, 390), (B, 390), (C, 400)]
    assert rules.allocate_credits(waiting, 0) == []


def test_numbers_symbols_and_days():
    assert rules.invoice_number(2026, 1) == "2026-0001"
    assert rules.invoice_number(2026, 12345) == "2026-12345"
    assert rules.variable_symbol("2026-0012") == "20260012"
    assert rules.due_date(date(2026, 12, 25)) == date(2027, 1, 8)
    assert rules.issue_from(date(2026, 9, 1)) == date(2026, 8, 18)
    due = date(2026, 9, 1)
    assert not rules.reminder_due(due, date(2026, 9, 7))
    assert rules.reminder_due(due, date(2026, 9, 8))
    assert not rules.late(due, date(2026, 9, 30))
    assert rules.late(due, date(2026, 10, 1))


def test_paid_and_outstanding_are_exact():
    assert not rules.is_paid(100, Decimal("99.99"))
    assert rules.is_paid(100, Decimal("100.00"))
    assert rules.is_paid(0, Decimal(0))
    assert str(rules.outstanding(7800, Decimal("100.50"))) == "7699.50"
    assert str(rules.outstanding(100, Decimal("250"))) == "0.00"


def test_the_bank_file_of_the_school():
    rows = rules.parse_bank_file(
        statement(
            "2026-09-03;7800.00;CZK;20260012;Novakova Jana;Songthrush Eliska",
            "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby",
        )
    )
    assert [(r.date, r.amount, r.currency, r.variable_symbol) for r in rows] == [
        (date(2026, 9, 3), Decimal("7800.00"), "CZK", "20260012"),
        (date(2026, 9, 4), Decimal("5400.00"), "CZK", ""),
    ]
    assert rows[0].message == "Songthrush Eliska"


def test_amounts_encodings_blank_lines_and_quotes():
    line = '2026-09-03;-12.5;eur;1;"Dvořák; Petr";Žluťoučký'
    for raw in (
        statement("", line, "", ""),
        b"\xef\xbb\xbf" + statement(line),
        statement(line).replace(b"\n", b"\r\n"),
        statement(line).decode().encode("cp1250"),
    ):
        (row,) = rules.parse_bank_file(raw)
        assert (row.amount, row.currency) == (Decimal("-12.50"), "EUR")
        assert (row.account_name, row.message) == ("Dvořák; Petr", "Žluťoučký")
    assert rules.parse_bank_file(statement()) == []


GOOD = "2026-09-03;100.00;CZK;1;a;b"


@pytest.mark.parametrize(
    ("raw", "line"),
    [
        (b"", 1),
        (b"date;amount;currency\n", 1),
        (b"\n" + statement(GOOD), 1),
        (statement(GOOD, "2026-09-03;100.00;CZK;1;a"), 3),
        (statement(GOOD + ";c"), 2),
        (statement(GOOD, "", "3.9.2026;100.00;CZK;1;a;b"), 4),
        (statement("2026-13-01;100.00;CZK;1;a;b"), 2),
        (statement("2026-09-03;100,00;CZK;1;a;b"), 2),
        (statement("2026-09-03;100.001;CZK;1;a;b"), 2),
        (statement("2026-09-03;1e3;CZK;1;a;b"), 2),
        (statement("2026-09-03;;CZK;1;a;b"), 2),
        (statement("2026-09-03;100.00;KC;1;a;b"), 2),
        (statement("2026-09-03;100.00;CZK;12345678901;a;b"), 2),
        (statement("2026-09-03;100.00;CZK;12a;a;b"), 2),
        (statement(GOOD, '2026-09-03;100.00;CZK;1;"a;b', GOOD), 3),
        (statement(GOOD) + b"2026-09-03;1;CZK;1;\x81;b\n", 3),  # neither encoding
        (statement(GOOD, "2026-09-03;1;CZK;1;\x00;b"), 3),
        (";;;;;\n".encode(), 1),
        (statement(";;;;;"), 2),
    ],
)
def test_a_malformed_file_is_refused_with_its_line(raw, line):
    with pytest.raises(rules.BankFileError) as refusal:
        rules.parse_bank_file(raw)
    assert refusal.value.line == line


def test_a_row_is_itself_by_its_fields_and_its_occurrence_in_the_file():
    one = rules.parse_bank_file(statement(GOOD))
    twice = rules.parse_bank_file(statement(GOOD, "2026-09-03;100;czk;1; a ;b"))
    first, second = rules.row_identities(twice)
    assert first != second
    assert rules.row_identities(one) == [first]
    other = rules.parse_bank_file(statement("2026-09-03;100.00;CZK;1;a;c"))
    assert rules.row_identities(other)[0] not in (first, second)


@pytest.mark.parametrize(
    ("row", "pays"),
    [
        ("2026-09-03;7800.00;CZK;1;a;b", True),
        ("2026-09-03;7800;CZK;1;a;b", True),
        ("2026-09-03;7799.99;CZK;1;a;b", False),
        ("2026-09-03;7800.01;CZK;1;a;b", False),
        ("2026-09-03;7800.00;EUR;1;a;b", False),
        ("2026-09-03;-7800.00;CZK;1;a;b", False),
    ],
)
def test_only_the_full_amount_in_crowns_pays_by_itself(row, pays):
    (line,) = rules.parse_bank_file(statement(row))
    assert rules.pays_alone(line, 7800) is pays


def test_the_callback_signature():
    signed = rules.signature("secret", b'{"a":1}')
    assert rules.signature_valid("secret", b'{"a":1}', signed)
    assert not rules.signature_valid("secret", b'{"a":2}', signed)
    assert not rules.signature_valid("other", b'{"a":1}', signed)
    assert not rules.signature_valid("secret", b'{"a":1}', None)
    assert not rules.signature_valid("secret", b'{"a":1}', "ž")


@pytest.mark.parametrize(
    ("language", "amount", "shown"),
    [
        ("cs", "14999.50", "14\xa0999,50\xa0Kč"),
        ("cs", "15560.00", "15\xa0560\xa0Kč"),
        ("en", "14999.50", "14,999.50\xa0CZK"),
        ("en", "1234567.00", "1,234,567\xa0CZK"),
    ],
)
def test_the_card_page_writes_money_in_its_language(language, amount, shown):
    html = card_page.render(
        language, number="2026-0001", amount=Decimal(amount), back_url="/", problem=None
    )
    assert f"<strong>{shown}</strong>" in html


# --- rentals -----------------------------------------------------------------------------

T1, T2 = date(2026, 9, 1), date(2027, 2, 1)
FIRST, SECOND, EARLIER = (UUID(uid(n)) for n in (11, 12, 10))


@pytest.mark.parametrize(
    ("term", "start", "returned", "covered"),
    [
        (FIRST, T1, None, True),
        (FIRST, T1, date(2026, 8, 20), True),  # the term it was rented for, even if back early
        (SECOND, T2, None, True),
        (SECOND, T2, date(2027, 1, 31), False),
        (SECOND, T2, date(2027, 2, 1), True),
        (SECOND, T2, date(2027, 3, 1), True),
        (EARLIER, date(2026, 2, 1), None, False),
    ],
)
def test_which_terms_a_rental_owes_rent_for(term, start, returned, covered):
    assert rules.rental_covers(term, start, FIRST, T1, returned) is covered


@pytest.mark.parametrize(
    ("billed", "good", "due"),
    [(False, None, True), (False, False, True), (False, True, False), (True, None, False)],
)
def test_the_deposit_is_billed_once(billed, good, due):
    assert rules.deposit_due(billed, good) is due


@pytest.mark.parametrize(
    ("billed", "paid", "good", "repaid", "state"),
    [
        (False, False, None, False, "not_billed"),
        (False, False, False, False, "not_billed"),
        (False, False, True, False, "not_charged"),
        (True, False, True, False, "unpaid"),
        (True, True, None, False, "paid"),
        (True, True, True, False, "to_repay"),
        (True, True, False, False, "kept"),
        (True, True, True, True, "repaid"),
    ],
)
def test_where_a_deposit_is(billed, paid, good, repaid, state):
    assert rules.deposit_state(billed, paid, good, repaid) == state


def test_instrument_labels():
    assert rules.instrument_label("violin", "3/4", "V-01", "cs") == "Housle 3/4, č. V-01"
    assert rules.instrument_label("violin", "3/4", "V-01", "en") == "Violin 3/4, no. V-01"
    assert rules.instrument_label("flute", None, "F-2", "cs") == "Flétna, č. F-2"


# --- pay ---------------------------------------------------------------------------------


def taught(teacher, day, kind, minutes):
    return rules.Taught(teacher, "Jana", date.fromisoformat(day), kind, minutes)


def test_the_rate_of_a_date():
    old, new = rules.Rate(date(2026, 1, 1), 400, 600), rules.Rate(date(2026, 10, 15), 500, 700)
    assert rules.rate_on([new, old], date(2025, 12, 31)) is None
    assert rules.rate_on([new, old], date(2026, 10, 14)) == old
    assert rules.rate_on([new, old], date(2026, 10, 15)) == new


def test_pay_uses_each_dates_rate_and_rounds_down_once():
    rates = {A: [rules.Rate(date(2026, 1, 1), 401, 600), rules.Rate(date(2026, 10, 15), 500, 700)]}
    lessons = [
        taught(A, "2026-10-05", "individual", 45),  # 45 x 401 = 18045
        taught(A, "2026-10-12", "group", 60),  # 60 x 600 = 36000
        taught(A, "2026-10-19", "individual", 45),  # 45 x 500 = 22500
        taught(A, "2026-10-20", "group", 45),  # 45 x 700 = 31500
        taught(A, "2026-10-26", "individual", 30),  # 30 x 500 = 15000
    ]
    rows, missing = rules.month_pay(lessons, rates)
    # 123045 / 60 = 2050.75
    assert rows == [rules.Pay(A, "Jana", 120, 105, 2050)]
    assert missing == []


def test_a_lesson_before_the_first_rate_names_the_teacher():
    rates = {A: [rules.Rate(date(2026, 10, 10), 400, 600)]}
    rows, missing = rules.month_pay(
        [taught(A, "2026-10-05", "individual", 45), taught(B, "2026-10-12", "group", 45)], rates
    )
    assert rows == []
    assert sorted(t for t, _ in missing) == [A, B]


@pytest.mark.parametrize(
    ("minutes", "text"), [(0, "0,00"), (30, "0,50"), (105, "1,75"), (40, "0,66"), (6000, "100,00")]
)
def test_hours_have_a_decimal_comma(minutes, text):
    assert rules.hours_text(minutes) == text


def test_the_pay_file():
    rows = [
        rules.Pay(A, "Dvořák; Petr", 90, 45, 900),
        *(rules.Pay(B, f"{sign}1+1", 30, 0, 1) for sign in "=+-@"),
    ]
    data = rules.pay_csv("2026-10", rows)
    assert data.startswith(b"\xef\xbb\xbf")
    assert data.decode("utf-8-sig").split("\r\n") == [
        "měsíc;učitel;individuální hodiny;skupinové hodiny;hodiny celkem;odměna Kč",
        '2026-10;"Dvořák; Petr";1,50;0,75;2,25;900',
        "2026-10;'=1+1;0,50;0,00;0,50;1",
        "2026-10;'+1+1;0,50;0,00;0,50;1",
        "2026-10;'-1+1;0,50;0,00;0,50;1",
        "2026-10;'@1+1;0,50;0,00;0,50;1",
        "",
    ]
